import re
from sqlalchemy import text
from .service import check


def configure(s, op, body):
    if op == "backup_settings":
        check(type(body.get("days")) is int and 1 <= body["days"] <= 3650)
        check(type(body.get("keep_count")) is int and 1 <= body["keep_count"] <= 100)
        check(
            type(body.get("enabled")) is bool
            and isinstance(body.get("folder"), str)
            and re.fullmatch("[a-zA-Z0-9_-]{1,64}", body["folder"])
            and body["folder"].lower() != "upgrades"
        )
        s.execute(
            text(
                "UPDATE backup_policy SET days=:days, keep_count=:keep_count, folder=:folder,enabled=:enabled WHERE id=1"
            ),
            body,
        )
    elif op == "backup_now":
        s.execute(
            text("UPDATE backup_policy SET requested=true,retry_after=0 WHERE id=1")
        )
    row = dict(
        s.execute(text("SELECT * FROM backup_policy WHERE id=1")).mappings().one()
    )
    row["next_run"] = (
        max(
            row["retry_after"],
            row["last_success"] + 86400 * row["days"]
            if row["last_success"] and not row["requested"]
            else 0,
        )
        if row["enabled"] or row["requested"]
        else None
    )
    return row
