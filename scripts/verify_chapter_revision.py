"""章节退改联端到端场景验证（独立临时数据库，不影响运行库）。

运行：PYTHONPATH=backend python3 -I scripts/verify_chapter_revision.py

直接驱动领域服务，覆盖需求：
1. 旧第4节拆为墙体/排水两个独立部分，同属一条原意见，留存原位置与历史证据；
2. 评审员已对旧意见提出修改、新稿重新提交后，回传不重复生成待办；
3. 先补墙体证据：墙体进入待复核、排水仍待核查；施工端按原号只能领到墙体备料许可；
4. 复核按稳定标识逐处进行，相似名称/未知标识不得自动确认；
5. 一次复核可同时覆盖两部分；已通过部分保持生效，再次补件不新增待办；
6. 任一隔离部分未办完，退改联不得关闭、方案整体不得核准；
7. 全部通过后退改联只关闭一次，方案可核准，完整审批只结一次。
"""
from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, "/workspace/backend")
_tmp = tempfile.mkdtemp(prefix="rcr-verify-")
os.environ["WORKBENCH_DB"] = os.path.join(_tmp, "verify.sqlite3")

import json  # noqa: E402

from app.services import service_for  # noqa: E402
from app.store import store  # noqa: E402

rcr = service_for("chapter_revision")
plan_service = service_for("remedy_plan")
PASS = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASS
    if not condition:
        raise AssertionError(f"❌ {name} {detail}")
    PASS += 1
    print(f"✅ {name}")


# ---------- 0. 种子数据：旧第4节退改联已开立，两部分均待补证 ----------
rows, total = rcr.list_entries()
check("种子退改联已登记", total == 1)
ticket = rows[0]
check("留存原章节位置", ticket["原章节位置"] == "旧版第4节 隔离措施")
check("两部分共同回应一条原意见", ticket["新版章节"].startswith("墙体隔离(SEC-WALL)、排水隔离(SEC-DRAIN)"))

detail = rcr.get_entry(1)
check("历史证据随联留存", detail["sections"][0]["history_evidence"][0]["round"] == 0)
check("两个独立部分初始待补证",
      [s["state"] for s in detail["sections"]] == ["待补证", "待补证"])
wall, drain = detail["sections"]
check("部分标识稳定且不同", wall["section_key"] == "SEC-WALL" and drain["section_key"] == "SEC-DRAIN")

# ---------- 1. 同一条意见回传/重复开立不产生第二件待办 ----------
entry, message = rcr.issue_ticket({
    "关联评审": "TECH-002", "关联方案": "REMEDY-003",
    "原意见摘要": "重复回传同一条隔离意见", "原章节位置": "旧版第4节 隔离措施",
    "sections": [
        {"section_key": "SEC-WALL", "section_name": "墙体隔离（改名也不新建）"},
        {"section_key": "SEC-DRAIN", "section_name": "排水隔离"},
    ],
})
check("重复开立被幂等拦截", entry is not None and "不重复生成待办" in message)
check("退改联仍只有一张", len(store.rows("chapter_revision")) == 1)

todos = rcr.open_todos()
check("初始待办为两个部分各一件", len(todos) == 2, json.dumps(todos, ensure_ascii=False))

# ---------- 2. 新稿发布同时只先补足新墙体隔离的证据 ----------
entry, message = rcr.submit_evidence(
    1, "SEC-WALL",
    "补充竖向阻隔墙渗透系数 1.2×10⁻⁹cm/s 检测报告与墙体完整性声测报告",
    submitter="周海涛",
)
check("墙体补证受理", entry is not None and "第1轮补证" in message)
sections = {s["section_key"]: s for s in entry["sections"]}
check("墙体进入待复核", sections["SEC-WALL"]["state"] == "待复核")
check("排水隔离仍需核查", sections["SEC-DRAIN"]["state"] == "待补证")
check("历史证据未被覆盖", sections["SEC-WALL"]["history_evidence"][0]["kind"] == "历史证据")
check("补证按轮次追加", sections["SEC-WALL"]["supplements"][0]["round"] == 1)

todos = rcr.open_todos()
check("补件后待办不膨胀", len(todos) == 2)
check("待办中两部分仍可追踪", {t["section_key"] for t in todos} == {"SEC-WALL", "SEC-DRAIN"})

# ---------- 3. 未知标识/相似名称不得自动确认 ----------
entry, message = rcr.review_section(1, ["SEC-WALL-LIKE"], True, reviewer="徐教授")
check("相似章节名不自动确认", entry is None and "不得按相似章节名称自动确认" in message)

entry, message = rcr.review_section(1, ["SEC-DRAIN"], True, reviewer="徐教授")
check("排水无证据不能复核", entry is None and "尚无补证证据" in message)

# ---------- 4. 墙体复核通过，提前进入现场备料 ----------
entry, message = rcr.review_section(
    1, ["SEC-WALL"], True, reviewer="徐教授、马高工",
    comment="渗透系数与完整性满足隔离要求", scope="竖向阻隔墙墙体材料及施工备料",
)
check("墙体复核通过", entry is not None)
sections = {s["section_key"]: s for s in entry["sections"]}
check("墙体保持生效状态", sections["SEC-WALL"]["state"] == "复核通过")
check("排水不受影响仍待核查", sections["SEC-DRAIN"]["state"] == "待补证")

scope = rcr.plan_scope("REMEDY-003")
check("可按原号查询", scope["plan_ref"] == "REMEDY-003")
check("仅墙体取得有依据的备料许可",
      [p["section_key"] for p in scope["material_permits"]] == ["SEC-WALL"]
      and scope["material_permits"][0]["basis"].startswith("RCR-001"))
check("排水仍在待办范围",
      [p["section_key"] for p in scope["pending_sections"]] == ["SEC-DRAIN"])
check("方案整体尚不可核准", scope["plan_approvable"] is False)

# 已通过部分再次补件不改变生效状态、不新增待办
entry, message = rcr.submit_evidence(1, "SEC-WALL", "补充墙体焊接工艺评定记录", submitter="周海涛")
sections = {s["section_key"]: s for s in entry["sections"]}
check("已确认部分补件后仍生效", sections["SEC-WALL"]["state"] == "复核通过")
todos = rcr.open_todos()
check("已通过部分退出待办，仅剩排水", len(todos) == 1 and todos[0]["section_key"] == "SEC-DRAIN")

# ---------- 5. 排水未办完时，退改联不得关闭、方案不得核准 ----------
entry, message = rcr.close_ticket(1, closer="冯雅丽")
check("未全部复核不得关闭", entry is None and "不能核准整个方案" in message)

entry, message = plan_service.run_action(3, "提交审批")
check("修复方案审批被闸门拦截", entry is None and "不能核准整个方案" in message, message)

# ---------- 6. 排水补证，一次复核同时覆盖两部分 ----------
entry, message = rcr.submit_evidence(
    1, "SEC-DRAIN",
    "补充截洪沟设计流量核算书及与下游 MONI-003 监测井衔接方案",
    submitter="周海涛",
)
check("排水补证受理", entry is not None)

entry, message = rcr.review_section(
    1, ["SEC-WALL", "SEC-DRAIN"], True,
    reviewer="徐教授、马高工", comment="两类隔离措施证据均满足要求",
    scope="排水隔离截洪沟及监测衔接施工",
)
check("一次复核覆盖两部分", entry is not None)
review_logs = {s["section_key"]: s["reviews"] for s in entry["sections"]}
check("两部分复核均可追踪", all(len(logs) >= 1 for logs in review_logs.values()))
check("复核记录含同次评审信息",
      review_logs["SEC-DRAIN"][-1]["sections"] == ["SEC-WALL", "SEC-DRAIN"])

scope = rcr.plan_scope("REMEDY-003")
check("两块均进入核准范围",
      sorted(p["section_key"] for p in scope["approved_sections"]) == ["SEC-DRAIN", "SEC-WALL"])
check("方案此时可核准", scope["plan_approvable"] is True)

# ---------- 7. 最终关闭只结一次 ----------
entry, message = rcr.close_ticket(1, closer="冯雅丽", comment="隔离章节全部复核通过")
check("退改联最终关闭", entry is not None and entry["status"] == "已关闭")
check("关闭结果唯一", bool(entry["closure"]["result"]))
entry2, message2 = rcr.close_ticket(1, closer="冯雅丽")
check("重复关闭被拒绝", entry2 is None and "不得二次关闭" in message2)

entry3, message3 = rcr.submit_evidence(1, "SEC-DRAIN", "关闭后补件")
check("关闭后拒绝补证", entry3 is None)

# 完整审批只结一次：闸门放行，方案动作成功
entry, message = plan_service.run_action(3, "提交审批")
check("退改联关闭后方案核准放行", entry is not None and entry["status"] == "实施中", message)

todos = rcr.open_todos()
check("关闭后无退改待办", len(todos) == 0)

# 通用裸动作/裸登记被引导到专属接口
entry, message = rcr.run_action(1, "关闭退改联")
check("通用动作入口拒绝无章节办理", entry is None)
entry, missing = rcr.create_entry({"关联方案": "REMEDY-003"})
check("裸登记被拒绝", entry is None and missing)

# 无退改联的方案不受闸门影响（保持原行为）
other, msg = plan_service.run_action(2, "提交审批")
check("无退改联方案审批不受影响", other is not None and other["status"] == "实施中", msg)

print(f"\n全部 {PASS} 项检查通过")
