from common.database import clamp_limit, query


def register(mcp) -> None:
    @mcp.tool()
    def list_recent_model_calls(limit: int = 20) -> dict:
        """List recent rows from llm_message."""
        size = clamp_limit(limit)
        rows = query(
            """
            SELECT *
            FROM agent_run
            ORDER BY 1 DESC
            LIMIT %s
            """,
            (size,),
        )
        return {"rows": rows}

    @mcp.tool()
    def count_calls_by_agent() -> dict:
        """Count llm_message rows grouped by agent name."""
        rows = query(
            """
            SELECT *
            FROM agent_run
            GROUP BY agent_name
            ORDER BY 1 DESC, 2 ASC
            """
        )
        return {"rows": rows}
