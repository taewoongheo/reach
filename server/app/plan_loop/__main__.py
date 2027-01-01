"""Measures the plan loop: `python -m app.plan_loop <command>`.

search    compare the ways to search, with the saved cases
cases     make new cases from random sources (uses the language model)
queries   write the queries of the cases again, after the prompt was changed
scripts   compare our newest scripts with those of the account the format was taken from
"""

import argparse
import asyncio

from app.formats.comparison import COMPARISON
from app.llm.client import llm
from app.plan_loop import script_evaluation, search_evaluation


async def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m app.plan_loop",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("command", choices=["search", "cases", "queries", "scripts"])
    parser.add_argument("--videos", type=int, default=70, help="how many of the cases")
    parser.add_argument("--papers", type=int, default=60, help="how many of the cases")
    parser.add_argument("--count", type=int, default=30, help="how many scripts")
    given = parser.parse_args()

    match given.command:
        case "search":
            for method, numbers in (await search_evaluation.measure()).items():
                print(f"{method:10}", *(f"{name} {value:.2f} " for name, value in numbers.items()))
        case "cases":
            await search_evaluation.write_cases(
                llm, COMPARISON, videos=given.videos, papers=given.papers
            )
        case "queries":
            await search_evaluation.rewrite_queries(llm, COMPARISON)
        case "scripts":
            for question, verdict in (
                await script_evaluation.measure(llm, count=given.count)
            ).items():
                print(f"{question}: {verdict.share:.0%} for the account")
                print(*(f"  - {reason}" for reason in verdict.reasons), sep="\n")


if __name__ == "__main__":
    asyncio.run(main())
