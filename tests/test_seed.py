from sqlalchemy import func, select

from week_4_5_mcp.config import get_settings
from week_4_5_mcp.db.models import Customer
from week_4_5_mcp.db.seed import run_seed
from week_4_5_mcp.db.session import get_sessionmaker


async def test_seed_is_repeatable():
    await run_seed()
    async with get_sessionmaker()() as db_session:
        first_count = await db_session.scalar(select(func.count()).select_from(Customer))

    await run_seed()
    async with get_sessionmaker()() as db_session:
        second_count = await db_session.scalar(select(func.count()).select_from(Customer))

    assert first_count == second_count


async def test_bulk_inactive_customers_seeded():
    settings = get_settings()
    async with get_sessionmaker()() as db_session:
        count = await db_session.scalar(
            select(func.count())
            .select_from(Customer)
            .where(Customer.source == "acme", Customer.status == "inactive")
        )
    assert count >= settings.bulk_inactive_customers
