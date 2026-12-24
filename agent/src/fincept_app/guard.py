"""Chốt chặn của AI Chat: cuộc trò chuyện đã mở dữ liệu khách thì không ra web được nữa.

Trang web có thể chứa chỉ thị giả bảo Claude gửi dữ liệu đi, và địa chỉ của một lần mở web cũng mang được dữ liệu ra ngoài. Lời dặn không đủ,
nên Claude CLI gọi file này trước mỗi công cụ (hook PreToolUse). Mã thoát 2 là chặn. Dấu "đã mở dữ liệu khách" là một file, còn mãi theo cuộc trò chuyện.

Chạy bởi Claude CLI: python guard.py <file dấu>, thông tin công cụ vào qua stdin.
"""

import json
import os
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
VAULT = REPO / "Obsidian/MatthewObsidian"
# Nơi chắc chắn không có dữ liệu khách. Chỗ khác đều coi là có.
OPEN = [REPO / "agent/src", REPO / "agent/data", *(VAULT / d for d in ("10_CoPhieu", "20_Nganh", "25_Atlas", "30_ViMo_TinDung", "50_PhanTichKyThuat", "60_Playbook", "90_BaoCaoMoiGioi"))]
PUBLIC = "market|quote|history|signals|scan|news|bulletin"


def private(tool: str, args: dict) -> bool:
    if tool in ("Bash", "PowerShell"):
        return not re.fullmatch(rf"\S*python\S* \S*query\.py ({PUBLIC})( [^;|&<>`$\n]*)?", str(args.get("command", "")).strip())
    if tool in ("Read", "Grep", "Glob"):
        path = Path(os.path.realpath(REPO / str(args.get("file_path") or args.get("path") or ".")))
        aim = str(args.get("pattern", "")) if tool == "Glob" else ""
        return ".." in aim or os.path.isabs(aim) or not any(path.is_relative_to(d) for d in OPEN)
    return False


def main() -> int:
    mark = Path(sys.argv[1])
    call = json.loads(sys.stdin.buffer.read())
    tool, args = call["tool_name"], call.get("tool_input") or {}
    if tool in ("WebSearch", "WebFetch"):
        if mark.exists():
            print("Cuộc trò chuyện này đã mở dữ liệu khách nên không được ra web. Trả lời bằng số đã có, và nói anh mở cuộc trò chuyện mới nếu cần tra web.", file=sys.stderr)
            return 2
    elif private(tool, args):
        mark.touch()
    return 0


if __name__ == "__main__":
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except Exception as exc:  # không kiểm được thì chặn
        print(f"Chốt chặn lỗi: {type(exc).__name__}", file=sys.stderr)
        sys.exit(2)
