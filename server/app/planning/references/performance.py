"""How well a post did, compared with what its account usually gets.

A small account and a large one can't be compared by their views. So every post is compared with
the ten posts its own account made around the same time.
"""

import uuid
from datetime import timedelta

from sqlalchemy import Float, Select, and_, cast, func, select
from sqlalchemy.orm import aliased

from app.tables import SourceRow

# A newer post is still collecting views, so its numbers say too little.
SETTLED_AFTER = timedelta(days=7)
NEIGHBORS = 10


def performances() -> Select[uuid.UUID, float, float]:
    """One row per post: `source_id`, `times_views` and `times_reactions`.

    2.0 means twice as much as usual. What is usual is the median of the five posts before and the
    five after. At both ends of an account there are fewer than five on one side, so the other side
    gives more. Posts of an account with too few posts are left out.
    """
    reactions = SourceRow.likes + SourceRow.saves + SourceRow.shares
    posts = (
        select(
            SourceRow.id,
            SourceRow.account,
            SourceRow.views,
            (cast(reactions, Float) / func.nullif(SourceRow.views, 0)).label("reactions"),
            func.row_number()
            .over(partition_by=SourceRow.account, order_by=(SourceRow.posted_at, SourceRow.id))
            .label("place"),
            func.count().over(partition_by=SourceRow.account).label("total"),
        )
        .where(
            SourceRow.account.is_not(None),
            SourceRow.measured_at - SourceRow.posted_at >= SETTLED_AFTER,
        )
        .cte("posts")
    )
    neighbor = aliased(posts)
    first = func.greatest(1, func.least(posts.c.place - NEIGHBORS // 2, posts.c.total - NEIGHBORS))
    is_neighbor = and_(
        neighbor.c.account == posts.c.account,
        neighbor.c.place.between(first, first + NEIGHBORS),
        neighbor.c.place != posts.c.place,
    )
    return (
        select(
            posts.c.id.label("source_id"),
            (posts.c.views / _median(neighbor.c.views)).label("times_views"),
            (posts.c.reactions / _median(neighbor.c.reactions)).label("times_reactions"),
        )
        .join(neighbor, is_neighbor)
        .where(posts.c.total > NEIGHBORS)
        .group_by(posts.c.id, posts.c.views, posts.c.reactions)
    )


def _median(column):
    return func.nullif(func.percentile_cont(0.5).within_group(column), 0)
