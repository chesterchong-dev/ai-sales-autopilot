"""Publish content to a client's WordPress site through the REST API (Application Passwords)."""
import httpx
import markdown as md


class PublishError(RuntimeError):
    pass


def configured(c: dict) -> bool:
    return bool(c.get("wp_url") and c.get("wp_user") and c.get("wp_app_password"))


def wordpress(c: dict, item: dict, status: str = "draft", client: httpx.Client | None = None) -> str:
    """Create a post (blog) or page (landing) and return its edit/view link.

    Posts go up as drafts by default, so someone at the client approves them in WordPress before they go live.
    """
    if not configured(c):
        raise PublishError("WordPress is not connected for this client.")
    base = c["wp_url"].rstrip("/")
    if not base.startswith(("http://", "https://")):
        base = "https://" + base
    endpoint = "pages" if item["kind"] == "landing" else "posts"
    payload = {
        "title": item["title"],
        "content": md.markdown(item["body"], extensions=["tables"]),
        "excerpt": item.get("meta_description", ""),
        "status": status,
    }
    own = client is None
    client = client or httpx.Client(timeout=30)
    try:
        r = client.post(f"{base}/wp-json/wp/v2/{endpoint}", json=payload,
                        auth=(c["wp_user"], c["wp_app_password"].replace(" ", "")))
    except httpx.HTTPError as e:
        raise PublishError(f"Could not reach WordPress: {e.__class__.__name__}") from e
    finally:
        if own:
            client.close()
    if r.status_code in (401, 403):
        raise PublishError("WordPress rejected the login. Check the username and Application Password.")
    if r.status_code >= 400:
        raise PublishError(f"WordPress returned {r.status_code}: {r.text[:200]}")
    data = r.json()
    return data.get("link") or f"{base}/?p={data.get('id')}"
