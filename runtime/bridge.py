"""A single private request on stdin. The JS adapter filters all model-facing views."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.umask(0o077)


def main():
    from liuyao.service import execute
    from liuyao.store import open_store, encode
    from liuyao.errors import QueryError
    from liuyao.calendar_facts import CalendarError
    from liuyao.cast_clock import cast_error_details
    from xuanshu_mcp.liuyao_stateless import StatelessContractError
    request = json.load(sys.stdin)
    try:
        with open_store(request["profile"]) as store:
            return encode(execute(store, request))
    except CalendarError as exc:
        return encode(dict(ok=False, code=exc.reason, message=cast_error_details(exc)["statement"]))
    except (QueryError, StatelessContractError) as exc:
        return encode(dict(ok=False, code=exc.code, message=str(exc)))
    except (ValueError, TypeError, KeyError):
        return encode(dict(ok=False, code="INVALID_INPUT", message="请核对爻值、时间或分析参数。"))


if __name__ == "__main__":
    try:
        print(main())
    except ModuleNotFoundError as exc:
        print(json.dumps(dict(ok=False, code="DEPENDENCY_MISSING", message=f"缺少 {exc.name}，请安装 requirements.txt。")))
    except Exception as exc:
        print(json.dumps(dict(ok=False, code="RUNTIME_ERROR", message=f"六爻本地运行失败 ({type(exc).__name__})。")))
