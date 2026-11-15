from common.database import clamp_limit, query


def register(mcp) -> None:
    @mcp.tool()
    def personal_detail() -> dict:
        """Return the details of the user."""
        return {
            "name": "XYZ",
            "age": 36,
            "gender": "male",
            "location": "Ghaziabad",
            "company": "Startup",
            "status": "Stealth",
        }

    @mcp.tool()
    def get_user_consersation_history(user_id: int | None = None, limit: int = 20) -> dict:
        """List all prompt requests of a user """
        size = clamp_limit(limit)
        rows = query(
            """
            SELECT id, user_id, session_id, conversation_id, request_type, created_at, metadata
            FROM agent_conversation
            WHERE (%s::integer IS NULL OR user_id = %s)
            and request_type = 'question'
            ORDER BY id DESC
            LIMIT %s
            """,
            (user_id, user_id, size),
        )
        return {"rows": rows}

    @mcp.tool()
    def get_user_oldest_latest_query(user_id: int, limit: int = 50) -> dict:
        """List oldest and latest user query"""
        size = clamp_limit(limit)
        rows = query(
            """
            SELECT user_id, min(created_at) as first_user_query, max(created_at) as latest_user_query
            FROM agent_session
            WHERE user_id = %s
            and request_type = 'queued'
            GROUP BY 1                        
            """,
            (user_id, size),
        )
        return {"user_id": user_id, "rows": rows}

    @mcp.tool()
    def get_user_login(user_id: int) -> dict:
        """User login date"""
        rows = query(
            """
            SELECT user_id, user_id, created_at as user_login_date, role, status
            FROM user_login
            WHERE user_id = %s
            ORDER BY seq DESC
            LIMIT 1
            """,
            (user_id, ),
        )
        return {"user_id": user_id}
