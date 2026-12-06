"""章节退改联领域服务。

技术评审按章节提出修改后，本模块负责把退改意见拆成可逐处补证、逐处复核的
「退改联」。核心约束（对应技术评审修改要求）：

- 一条原退改意见只允许开立一张退改联，回传或多次补件复用同一张，不产生第二件待办；
- 旧章节若在新稿拆成多个独立部分（如旧第4节拆为墙体隔离、排水隔离），每个部分
  持有稳定的部分标识 ``section_key``，复核按标识逐处进行，绝不按章节名称自动确认；
- 退改联留存原章节位置与历史证据快照，补证证据按轮次追加，不覆盖历史；
- 原退改意见只有一项最终关闭结果；任何必须复核的部分未办完，退改联不得关闭，
  修复方案整体也不得核准；
- 同一次复核可以同时覆盖同一退改联的多个部分；已通过的部分保持生效状态，可提前
  进入现场备料，施工端按原方案号查询实际已被核准的工作范围。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store

# 部分（章节）状态机
SECTION_PENDING = "待补证"
SECTION_SUBMITTED = "待复核"
SECTION_PASSED = "复核通过"
SECTION_REJECTED = "复核退回"

# 退改联整体状态
TICKET_OPEN = "补证中"
TICKET_CLOSED = "已关闭"

# 退改联级动作仍登记在通用动作表内，保证工作台通用视图能看到状态流转；
# 真正的分章节补证/复核走 chapter_revision 专属路由。
ISSUE_ACTION = "开立退改联"
CLOSE_ACTION = "关闭退改联"


class ChapterRevisionService(BaseModuleService):
    MODULE = "chapter_revision"
    ENTITY = "章节退改联"
    OPERATION_TERM = "开立退改联"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "退改联编号", "关联评审", "关联方案", "原意见摘要", "原章节位置",
        "新版章节", "待补证部分", "已通过部分", "当前状态", "开立日期", "备注说明",
    ]
    REQUIRED_FIELDS = ["关联评审", "关联方案", "原意见摘要", "原章节位置"]
    STATUS_ORDER = [TICKET_OPEN, TICKET_CLOSED]
    ACTION_RULES = {ISSUE_ACTION: TICKET_OPEN, CLOSE_ACTION: TICKET_CLOSED}
    NEGATIVE_ACTIONS = []

    # ------------------------------------------------------------------
    # 工作台通用接口的覆写：本模块不允许走无参数的通用动作与裸登记
    # ------------------------------------------------------------------
    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        return None, ["章节退改联必须通过「开立退改联」接口并携带拆分章节后创建"]

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        return None, "章节退改联的补证、复核与关闭必须携带章节标识，走专属接口办理"

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        ticket = super().get_entry(entry_id)
        if ticket is not None:
            self._refresh(ticket)
        return ticket

    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(store.rows(self.MODULE))
        for ticket in rows:
            self._refresh(ticket)
        for field, expected in (filters or {}).items():
            if field in self.LIST_FIELDS:
                rows = [
                    row for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        if keyword:
            rows = [
                row for row in rows
                if keyword.casefold() in str(row.get("退改联编号", "")).casefold()
                or keyword.casefold() in str(row.get("关联方案", "")).casefold()
                or keyword.casefold() in str(row.get("关联评审", "")).casefold()
            ]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    # ------------------------------------------------------------------
    # 领域动作
    # ------------------------------------------------------------------
    def issue_ticket(self, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        """评审员对一条评审意见开立退改联，可同时登记新稿对旧章节的拆分。"""
        required = ["关联评审", "关联方案", "原意见摘要", "原章节位置", "sections"]
        missing = [name for name in required if not payload.get(name)]
        if missing:
            return None, f"缺少必填字段：{'、'.join(missing)}"

        sections = payload.get("sections") or []
        if not isinstance(sections, list) or not sections:
            return None, "退改联至少要登记一个待补证章节部分"

        with store.edit(self.MODULE):
            rows = store.rows(self.MODULE)
            review_ref = str(payload["关联评审"]).strip()
            plan_ref = str(payload["关联方案"]).strip()

            # 幂等：同一评审意见 + 同一方案只允许一张退改联，回传/两次补件不产生第二件待办
            existing = next(
                (row for row in rows
                 if row.get("关联评审") == review_ref and row.get("关联方案") == plan_ref),
                None,
            )
            if existing is not None:
                self._refresh(existing)
                return existing, "该评审意见已开立退改联，后续补证复用原退改联，不重复生成待办"

            normalized: list[dict[str, Any]] = []
            seen_keys: set[str] = set()
            for index, raw in enumerate(sections, start=1):
                if not isinstance(raw, dict):
                    return None, "sections 必须是章节部分对象数组"
                key = str(raw.get("section_key") or "").strip()
                name = str(raw.get("section_name") or "").strip()
                if not key or not name:
                    return None, "每个章节部分必须提供 section_key 与 section_name"
                if key in seen_keys:
                    return None, f"章节部分标识 {key} 重复，无法逐处追踪"
                seen_keys.add(key)
                normalized.append({
                    "section_key": key,
                    "section_name": name,
                    # 拆分后的两个部分共同指向同一条原意见、同一个原章节位置
                    "origin_section": str(payload["原章节位置"]).strip(),
                    "origin_opinion": str(payload["原意见摘要"]).strip(),
                    "state": SECTION_PENDING,
                    "round": 0,
                    # 历史证据：评审退改时留存的原始证据快照，后续补证只追加不改写
                    "history_evidence": [
                        {
                            "round": 0,
                            "kind": "历史证据",
                            "content": str(raw.get("history_evidence") or "").strip(),
                        }
                    ],
                    "supplements": [],
                    "reviews": [],
                    "approved_scope": None,
                })

            ticket_id = max((int(row.get("id", 0)) for row in rows), default=0) + 1
            ticket: dict[str, Any] = {
                "id": ticket_id,
                "退改联编号": f"RCR-{ticket_id:03d}",
                "关联评审": review_ref,
                "关联方案": plan_ref,
                "原意见摘要": str(payload["原意见摘要"]).strip(),
                "原章节位置": str(payload["原章节位置"]).strip(),
                "新版章节": "、".join(
                    f"{item['section_name']}({item['section_key']})" for item in normalized
                ),
                "开立日期": str(payload.get("开立日期") or "").strip(),
                "备注说明": str(payload.get("备注说明") or "").strip(),
                "status": TICKET_OPEN,
                "pending": True,
                "abnormal": False,
                "sections": normalized,
                # 最终关闭结果全局唯一，关闭后写入；重复关闭被拒绝
                "closure": None,
                "events": [
                    {
                        "event": ISSUE_ACTION,
                        "detail": f"依据 {review_ref} 开立，原章节位置：{payload['原章节位置']}",
                    }
                ],
            }
            self._refresh(ticket)
            rows.append(ticket)
            return ticket, "章节退改联已开立，编制人可在原审批点逐处补证"

    def submit_evidence(
        self,
        ticket_id: int,
        section_key: str,
        evidence: str,
        *,
        round_no: int | None = None,
        submitter: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        """编制人在原审批点对某个章节部分补交证据；历史证据保留，按轮次追加。"""
        with store.edit(self.MODULE):
            ticket = store.find(self.MODULE, ticket_id)
            if ticket is None:
                return None, f"章节退改联 {ticket_id} 不存在或已归档"
            if ticket.get("closure"):
                return None, "退改联已最终关闭，不能再补交证据"
            section = self._find_section(ticket, section_key)
            if section is None:
                return None, (
                    f"章节部分 {section_key} 不在退改联 {ticket['退改联编号']} 内，"
                    "不得按相似章节名称自动挂接"
                )
            if not str(evidence or "").strip():
                return None, "补证内容不能为空"

            next_round = int(round_no) if round_no else section["round"] + 1
            record = {
                "round": next_round,
                "content": str(evidence).strip(),
                "submitter": str(submitter or "").strip(),
            }
            section["supplements"].append(record)
            section["round"] = next_round
            # 已通过的部分再次补件不改变其生效状态；待补证/退回的部分进入待复核
            if section["state"] != SECTION_PASSED:
                section["state"] = SECTION_SUBMITTED
            ticket["events"].append({
                "event": "章节补证",
                "detail": f"{section['section_name']}({section_key}) 第{next_round}轮补证",
            })
            self._refresh(ticket)
            return ticket, f"{section['section_name']} 第{next_round}轮补证已提交，等待复核"

    def review_section(
        self,
        ticket_id: int,
        section_keys: list[str],
        passed: bool,
        *,
        reviewer: str = "",
        comment: str = "",
        scope: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        """评审员按稳定标识逐处复核；同一次复核可覆盖同一退改联的多个部分。"""
        if not section_keys:
            return None, "复核必须明确至少一个章节部分标识"
        with store.edit(self.MODULE):
            ticket = store.find(self.MODULE, ticket_id)
            if ticket is None:
                return None, f"章节退改联 {ticket_id} 不存在或已归档"
            if ticket.get("closure"):
                return None, "退改联已最终关闭，复核结果不再变更"

            targets = []
            for key in section_keys:
                section = self._find_section(ticket, str(key).strip())
                if section is None:
                    return None, (
                        f"章节部分 {key} 不在退改联 {ticket['退改联编号']} 内，"
                        "不得按相似章节名称自动确认"
                    )
                if section["state"] == SECTION_PENDING and not section["supplements"]:
                    return None, f"{section['section_name']}({key}) 尚无补证证据，不能复核"
                targets.append(section)

            review_record = {
                "reviewer": str(reviewer or "").strip(),
                "comment": str(comment or "").strip(),
                "result": "通过" if passed else "退回",
                "sections": [item["section_key"] for item in targets],
            }
            for section in targets:
                section["state"] = SECTION_PASSED if passed else SECTION_REJECTED
                section["reviews"].append(review_record)
                if passed:
                    # 记录这一处实际被核准的工作范围，供施工端按原方案号查询
                    section["approved_scope"] = str(scope or "").strip() or section["section_name"]
            ticket["events"].append({
                "event": "章节复核",
                "detail": (
                    f"一次复核覆盖：{'、'.join(item['section_key'] for item in targets)}，"
                    f"结论：{review_record['result']}"
                ),
            })
            self._refresh(ticket)
            return ticket, (
                f"复核完成：{'、'.join(item['section_name'] for item in targets)}"
                f"{'已通过并保留生效状态' if passed else '已退回继续补证'}"
            )

    def close_ticket(
        self, ticket_id: int, *, closer: str = "", comment: str = ""
    ) -> tuple[dict[str, Any] | None, str]:
        """最终关闭：所有必须复核的部分通过后才允许，且一张退改联只关闭一次。"""
        with store.edit(self.MODULE):
            ticket = store.find(self.MODULE, ticket_id)
            if ticket is None:
                return None, f"章节退改联 {ticket_id} 不存在或已归档"
            if ticket.get("closure"):
                return None, "原退改意见已有关闭结果，不得二次关闭"
            unfinished = [
                f"{item['section_name']}({item['section_key']})"
                for item in ticket["sections"]
                if item["state"] != SECTION_PASSED
            ]
            if unfinished:
                return None, (
                    "仍有必须复核的隔离部分未办完，不能核准整个方案："
                    + "、".join(unfinished)
                )
            ticket["closure"] = {
                "result": "全部章节复核通过，退改联最终关闭",
                "closer": str(closer or "").strip(),
                "comment": str(comment or "").strip(),
            }
            ticket["events"].append({"event": CLOSE_ACTION, "detail": ticket["closure"]["result"]})
            self._refresh(ticket)
            return ticket, "退改联已最终关闭，原退改意见仅保留这一项关闭结果"

    # ------------------------------------------------------------------
    # 查询：原方案号视角的实际核准范围
    # ------------------------------------------------------------------
    def plan_scope(self, plan_ref: str) -> dict[str, Any]:
        """编制人/施工端从原方案号查询退改联下实际已被核准的工作范围。"""
        tickets = [
            self.get_entry(row["id"])
            for row in store.rows(self.MODULE)
            if row.get("关联方案") == plan_ref
        ]
        tickets = [ticket for ticket in tickets if ticket is not None]
        approved: list[dict[str, Any]] = []
        pending: list[dict[str, Any]] = []
        for ticket in tickets:
            for section in ticket["sections"]:
                item = {
                    "ticket": ticket["退改联编号"],
                    "section_key": section["section_key"],
                    "section_name": section["section_name"],
                    "origin_section": section["origin_section"],
                    "state": section["state"],
                    "approved_scope": section["approved_scope"],
                    "round": section["round"],
                }
                if section["state"] == SECTION_PASSED:
                    approved.append(item)
                else:
                    pending.append(item)
        # 闸门条件：任何必须复核的隔离部分未办完，整个方案即不可核准
        unfinished = self.unfinished_sections(plan_ref)
        return {
            "plan_ref": plan_ref,
            "ticket_count": len(tickets),
            "approved_sections": approved,
            "pending_sections": pending,
            # 部分备料许可：只有明确通过的部分可领取，未通过部分不在许可内
            "material_permits": [
                {
                    "ticket": item["ticket"],
                    "section_key": item["section_key"],
                    "scope": item["approved_scope"],
                    "basis": f"{item['ticket']} 章节复核通过记录",
                }
                for item in approved
            ],
            # 整个方案是否可核准：任一隔离部分未复核通过即阻断
            "plan_approvable": not unfinished,
            "blocking_reason": (
                "存在未办完复核的隔离部分：" + "、".join(
                    f"{item['ticket']}#{item['section_name']}" for item in unfinished
                )
                if unfinished else "全部隔离部分复核通过，方案可核准"
            ),
            "closed": all(ticket.get("closure") is not None for ticket in tickets) if tickets else True,
        }

    def unfinished_sections(self, plan_ref: str) -> list[dict[str, str]]:
        """返回某方案下所有尚未复核通过的隔离部分，供审批闸门使用。"""
        result: list[dict[str, str]] = []
        for row in store.rows(self.MODULE):
            if row.get("关联方案") != plan_ref:
                continue
            ticket = self.get_entry(row["id"])
            if ticket is None:
                continue
            for section in ticket["sections"]:
                if section["state"] != SECTION_PASSED:
                    result.append({
                        "ticket": ticket["退改联编号"],
                        "section_key": section["section_key"],
                        "section_name": section["section_name"],
                        "state": section["state"],
                    })
        return result

    def open_todos(self) -> list[dict[str, Any]]:
        """待办视图：同一条意见无论补件几轮都只出现一次（以退改联为单位）。"""
        todos: list[dict[str, Any]] = []
        for row in store.rows(self.MODULE):
            ticket = self.get_entry(row["id"])
            if ticket is None or ticket.get("closure"):
                continue
            for section in ticket["sections"]:
                if section["state"] in (SECTION_PENDING, SECTION_SUBMITTED, SECTION_REJECTED):
                    todos.append({
                        "ticket": ticket["退改联编号"],
                        "plan_ref": ticket["关联方案"],
                        "section_key": section["section_key"],
                        "section_name": section["section_name"],
                        "state": section["state"],
                        "round": section["round"],
                    })
        return todos

    # ------------------------------------------------------------------
    # 内部工具
    # ------------------------------------------------------------------
    @staticmethod
    def _find_section(ticket: dict[str, Any], section_key: str) -> dict[str, Any] | None:
        # 严格按稳定标识匹配，禁止按章节名称相似性自动确认
        return next(
            (item for item in ticket.get("sections", []) if item["section_key"] == section_key),
            None,
        )

    @staticmethod
    def _refresh(ticket: dict[str, Any]) -> None:
        """根据各部分状态回写退改联扁平字段与整体待办标志。"""
        sections = ticket.get("sections", [])
        passed = [s for s in sections if s["state"] == SECTION_PASSED]
        waiting = [s for s in sections if s["state"] != SECTION_PASSED]
        ticket["待补证部分"] = "、".join(
            f"{s['section_name']}({s['section_key']})" for s in waiting
        )
        ticket["已通过部分"] = "、".join(
            f"{s['section_name']}({s['section_key']})" for s in passed
        )
        if ticket.get("closure"):
            ticket["status"] = TICKET_CLOSED
            ticket["当前状态"] = TICKET_CLOSED
            ticket["pending"] = False
        else:
            ticket["status"] = TICKET_OPEN
            ticket["当前状态"] = TICKET_OPEN
            # 待办以退改联为单位：只要还有未通过部分就有待办，重复补件不新增待办
            ticket["pending"] = bool(waiting)
