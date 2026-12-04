"""ORM models. Importing this package registers every table on ``Base.metadata``
(Alembic's env.py imports it so autogenerate and migration tests see all tables)."""

from app.models.catalogue import Brand, Category, Product, ProductMatch, ProductOffer, Provider
from app.models.ocr_extraction import OcrExtraction
from app.models.refresh_token import RefreshToken
from app.models.shopping_list import ShoppingList, ShoppingListItem
from app.models.user import User

__all__ = [
    "Brand",
    "Category",
    "OcrExtraction",
    "Product",
    "ProductMatch",
    "ProductOffer",
    "Provider",
    "RefreshToken",
    "ShoppingList",
    "ShoppingListItem",
    "User",
]
