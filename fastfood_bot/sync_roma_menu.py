"""
CLI import buyrug'i:
    python -m sync_roma_menu --limit 200
    python -m sync_roma_menu --channel romapizza_bukhara --limit 200 --dry-run
"""

import argparse
import asyncio
import logging
import os
import sys

from dotenv import load_dotenv

load_dotenv()

from database.connection import close_db_pool, init_db_pool
from database.crud import init_database
from utils.channel_parser import DEFAULT_CHANNEL
from utils.sync_service import sync_roma_channel


async def _run_cli(channel: str, limit: int, dry_run: bool):
    await init_db_pool()
    await init_database()
    try:
        print(f"🔄 @{channel} kanalidan oxirgi {limit} ta post sinxronlanmoqda (dry_run={dry_run})...")
        result = await sync_roma_channel(channel=channel, limit=limit, dry_run=dry_run)
        print(
            f"\n✅ Sinxronizatsiya yakunlandi ({result['mode']}):\n"
            f"  📡 Kanal: @{result['channel']}\n"
            f"  🔍 Skaner qilingan: {result['scanned']} ta\n"
            f"  🆕 Yangi qo'shilgan: {result['added']} ta\n"
            f"  ♻️ Yangilangan: {result['updated']} ta\n"
            f"  📋 Draft (narxi yo'q): {result['drafts']} ta\n"
            f"  ⏭ O'zgarmagan (skip): {result['skipped']} ta\n"
        )
    finally:
        await close_db_pool()


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Roma Pizza (@romapizza_bukhara) menyu sinxronizatori")
    parser.add_argument("--channel", default=DEFAULT_CHANNEL, help="Telegram kanal username (default: romapizza_bukhara)")
    parser.add_argument("--limit", type=int, default=200, help="O'qiladigan postlar soni (default: 200)")
    parser.add_argument("--dry-run", action="store_true", help="Bazaga yozmasdan faqat tahlil qilish")
    args = parser.parse_args()

    asyncio.run(_run_cli(args.channel, args.limit, args.dry_run))


if __name__ == "__main__":
    # fastfood_bot papkasidan chaqirilganda importlar ishlashi uchun
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    main()
