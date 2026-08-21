import asyncio

from week_4_5_mcp.db.seed import run_seed


if __name__ == "__main__":
    asyncio.run(run_seed())
