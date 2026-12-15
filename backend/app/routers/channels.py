from fastapi import APIRouter, Depends

from ..deps import AuthContext, get_current_auth
from ..responses import success

router = APIRouter()

CHANNELS = [
    {
        "name": "Facebook Page RealEstate",
        "platform": "facebook",
        "connected": True,
        "last_sync": "Ít phút trước",
        "messages_count": 5,
        "comments_count": 42,
        "metrics": {"followers": 0, "reach": 0, "conversions": 0},
    },
    {
        "name": "Zalo Official Account Land",
        "platform": "zalo",
        "connected": True,
        "last_sync": "5 phút trước",
        "messages_count": 8,
        "comments_count": 0,
        "metrics": {"followers": 0, "reach": 0, "conversions": 0},
    },
    {
        "name": "TikTok Business Account",
        "platform": "tiktok",
        "connected": True,
        "last_sync": "10 phút trước",
        "messages_count": 2,
        "comments_count": 154,
        "metrics": {"followers": 0, "reach": 0, "conversions": 0},
    },
    {
        "name": "Website Customer LiveChat",
        "platform": "website",
        "connected": True,
        "last_sync": "Chào đón liên tục",
        "messages_count": 4,
        "comments_count": 0,
        "metrics": {"followers": 0, "reach": 0, "conversions": 0},
    },
    {
        "name": "Instagram Business Profile",
        "platform": "facebook",
        "connected": False,
        "last_sync": "Không có kết nối",
        "messages_count": 0,
        "comments_count": 0,
        "metrics": {"followers": 0, "reach": 0, "conversions": 0},
    },
]


@router.get("/api/channels")
def list_channels(ctx: AuthContext = Depends(get_current_auth)):
    return success(CHANNELS)
