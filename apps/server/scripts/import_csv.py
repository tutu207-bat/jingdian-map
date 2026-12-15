"""把 data/ 下的景点与讲解词 CSV 导入数据库（任务一收尾）。

用法（项目根目录）：
    uv run python apps/server/scripts/import_csv.py
    uv run python apps/server/scripts/import_csv.py --reset   # 先清空两张表再导，慎用

分层位置：运维脚本，直接操作 scenic_spot / guide_text 两张表。
依赖方向：scripts → app.config；不经过 api 层，与 migrate.py / create_admin.py 同级。

关键约束（对应 docs/01 任务一判据）：
- 幂等：重复运行不会新增重复行。景点靠 name 唯一键 + ON DUPLICATE KEY UPDATE；
  讲解词没有唯一键，按 (spot_id, title) 先查后插。
- CSV 用 utf-8-sig 读取，有无 BOM 都能正确解析表头。
- 经度为 lng、纬度为 lat，CSV 列顺序就是 lng,lat，不换算。
- 讲解词 CSV 用 spot_name 关联景点，导入前先建 name → id 映射。
- 全程一个事务：任一行失败则整体回滚，不留半截数据。
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import pymysql
from pymysql.cursors import DictCursor

SERVER_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = SERVER_DIR.parents[1]
sys.path.insert(0, str(SERVER_DIR))

from app.config import settings

DATA_DIR = ROOT_DIR / "data"

# scenic_spots.csv 列顺序（与表字段一一对应，create_time/update_time 走默认值）
SPOT_COLUMNS = [
    "name", "category", "district", "lng", "lat", "address",
    "open_time", "ticket", "image", "summary", "description",
    "status", "is_recommend", "sort_order",
]


def connect():
    """导入专用连接：指定库、DictCursor、关闭自动提交、会话时区固定东八区。"""
    return pymysql.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        database=settings.db_name,
        charset=settings.db_charset,
        cursorclass=DictCursor,
        autocommit=False,
        init_command="SET time_zone = '+08:00'",
    )


def read_csv(path: Path) -> list[dict[str, str]]:
    """读取 CSV，utf-8-sig 自动去掉 BOM；缺列在调用处校验。"""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def require_columns(rows: list[dict[str, str]], columns: list[str], path: Path) -> None:
    """表头缺列时尽早报错，避免导入到一半才发现字段名对不上。"""
    if not rows:
        raise RuntimeError(f"CSV 无数据行: {path}")
    missing = [column for column in columns if column not in rows[0]]
    if missing:
        raise RuntimeError(f"CSV 缺列 {missing}: {path}")


def import_spots(cursor, rows: list[dict[str, str]]) -> tuple[int, int, int]:
    """导入景点。靠 name 唯一键判重：不存在则插入，存在但字段变了才更新。

    返回 (inserted, updated, unchanged)。行数恒定 = CSV 行数，重跑不产生重复行。
    """
    inserted = updated = unchanged = 0
    for row in rows:
        values = {column: row[column].strip() for column in SPOT_COLUMNS}
        name = values["name"]
        cursor.execute(
            "SELECT * FROM scenic_spot WHERE name = %s LIMIT 1", (name,)
        )
        existing = cursor.fetchone()
        if existing is None:
            cursor.execute(
                f"INSERT INTO scenic_spot ({', '.join(SPOT_COLUMNS)}) "
                f"VALUES ({', '.join(['%s'] * len(SPOT_COLUMNS))})",
                [values[column] for column in SPOT_COLUMNS],
            )
            inserted += 1
            continue

        # 只把真正变化的字段写回，重跑且无改动时保持 unchanged。
        # 注意不能用 `existing[column] or ""`：整数 0 / 0.0 会被 or 当成假值变成 ""，
        # 导致 status / is_recommend / sort_order 的 0 每次都被误判为“变化”。
        changed = {
            column: values[column]
            for column in SPOT_COLUMNS
            if column != "name"
            and ("" if existing[column] is None else str(existing[column])) != values[column]
        }
        if changed:
            assignments = ", ".join(f"{column} = %s" for column in changed)
            cursor.execute(
                f"UPDATE scenic_spot SET {assignments} WHERE id = %s",
                [*changed.values(), existing["id"]],
            )
            updated += 1
        else:
            unchanged += 1
    return inserted, updated, unchanged


def load_spot_name_to_id(cursor) -> dict[str, int]:
    """读取现有景点，建 name → id 映射，供讲解词把 spot_name 换成 spot_id。"""
    cursor.execute("SELECT id, name FROM scenic_spot")
    return {row["name"]: row["id"] for row in cursor.fetchall()}


def import_guides(
    cursor, rows: list[dict[str, str]], name_to_id: dict[str, int]
) -> tuple[int, int]:
    """导入讲解词。无唯一键，按 (spot_id, title) 判重。

    返回 (inserted, skipped)。引用不到的景点名会报错，避免产生孤儿数据。
    """
    inserted = skipped = 0
    for row in rows:
        spot_name = row["spot_name"].strip()
        title = row["title"].strip()
        spot_id = name_to_id.get(spot_name)
        if spot_id is None:
            raise RuntimeError(f"讲解词引用的景点不存在: {spot_name!r}")

        cursor.execute(
            "SELECT id FROM guide_text WHERE spot_id = %s AND title = %s LIMIT 1",
            (spot_id, title),
        )
        if cursor.fetchone():
            skipped += 1
            continue

        cursor.execute(
            """
            INSERT INTO guide_text (spot_id, title, content, source, sort_order)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                spot_id,
                title,
                row["content"].strip(),
                row["source"].strip(),
                int(row["sort_order"].strip() or 0),
            ),
        )
        inserted += 1
    return inserted, skipped


def reset_tables(cursor) -> None:
    """清空两张表（先子表后父表），仅 --reset 时调用。

    顺带把自增主键归零：DELETE 不会重置 AUTO_INCREMENT，否则重建后 id 从旧值继续，
    交付手册核对和调试时容易困惑。
    """
    cursor.execute("DELETE FROM guide_text")
    cursor.execute("DELETE FROM scenic_spot")
    cursor.execute("ALTER TABLE guide_text AUTO_INCREMENT = 1")
    cursor.execute("ALTER TABLE scenic_spot AUTO_INCREMENT = 1")


def main() -> None:
    parser = argparse.ArgumentParser(description="导入景点与讲解词 CSV")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="导入前先清空 scenic_spot / guide_text（会丢失手动改动，慎用）",
    )
    args = parser.parse_args()

    spot_path = DATA_DIR / "scenic_spots.csv"
    guide_path = DATA_DIR / "guide_texts.csv"

    spot_rows = read_csv(spot_path)
    guide_rows = read_csv(guide_path)
    require_columns(spot_rows, SPOT_COLUMNS, spot_path)
    require_columns(guide_rows, ["spot_name", "title", "content", "source", "sort_order"], guide_path)

    conn = connect()
    try:
        with conn.cursor() as cursor:
            if args.reset:
                reset_tables(cursor)
                print("reset cleared scenic_spot / guide_text")

            spots_inserted, spots_updated, spots_unchanged = import_spots(cursor, spot_rows)
            name_to_id = load_spot_name_to_id(cursor)
            guides_inserted, guides_skipped = import_guides(cursor, guide_rows, name_to_id)
        conn.commit()

        print(
            f"scenic_spot: inserted={spots_inserted} updated={spots_updated} "
            f"unchanged={spots_unchanged} total={len(spot_rows)}"
        )
        print(
            f"guide_text:  inserted={guides_inserted} skipped={guides_skipped} "
            f"total={len(guide_rows)}"
        )

        # 核对库内实际行数，对应任务一判据 scenic=10 / guide=12
        with conn.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) AS n FROM scenic_spot")
            spot_count = cursor.fetchone()["n"]
            cursor.execute("SELECT COUNT(*) AS n FROM guide_text")
            guide_count = cursor.fetchone()["n"]
        print(f"verify: scenic_spot={spot_count} guide_text={guide_count}")
    except Exception:
        conn.rollback()
        print("import failed, rolled back")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
