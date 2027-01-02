"""Fills the database with sources: `python -m app.planning.references <command>`.

formats   write the formats in the code to the database
accounts  the newest posts of every TikTok account on the list (paid)
papers    studies from PubMed (free)
comments  the comments of posts that people reacted to (paid)
read      take the facts out of everything that wasn't read yet (uses the language model)

Each command runs only once at a time.
"""

import argparse
import asyncio
import logging

from app.db import SessionLocal
from app.engine.llm.client import llm
from app.planning.formats import store as formats
from app.planning.references.collecting import accounts, collect
from app.planning.references.lock import AlreadyRunning, only_one
from app.planning.references.reading import reader

COMMANDS = ["formats", "accounts", "papers", "comments", "read"]


async def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m app.planning.references",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("command", choices=COMMANDS)
    parser.add_argument("names", nargs="*", help="only these accounts")
    parser.add_argument("--pages", type=int, default=1, help="35 posts each, for every account")
    parser.add_argument("--fresh", action="store_true", help="ask again for what is on disk")
    parser.add_argument("--limit", type=int, default=40, help="papers for every query")
    parser.add_argument("--empty", action="store_true", help="read again what gave no facts")
    given = parser.parse_args()
    try:
        async with only_one(given.command):
            await run(given)
    except AlreadyRunning as error:
        parser.exit(1, f"{error}\n")


async def run(given: argparse.Namespace) -> None:
    match given.command:
        case "formats":
            async with SessionLocal() as session:
                await formats.save_built_in(session)
                await session.commit()
        case "accounts":
            handles = given.names or accounts.TIKTOK
            await collect.collect_accounts(handles, pages=given.pages, fresh=given.fresh)
        case "papers":
            await collect.collect_papers(accounts.PUBMED, limit=given.limit)
        case "comments":
            await collect.collect_comments()
        case "read":
            await reader.read_all(llm, empty=given.empty)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    asyncio.run(main())
