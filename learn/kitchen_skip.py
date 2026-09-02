"""后厨不显示出前台就能给的类型。

Square 菜单类目（店里确认 + 后台实际还有别名）：
Dessert/Desserts, Refreshing Coolers, Beverage, Hot Drinks,
Bottled & Draught Beer / Bottled Beer / Draught Beer,
Wine, Tap Water, Bag/take away box。
优先对类目名；没有类目权限时，再用菜名判断属于哪一类。
"""

SKIP_TYPES = {"drink", "alcohol", "dessert", "packaging"}

SKIP_CATEGORY_NAMES = {
    "beverage",
    "dessert",
    "desserts",
    "refreshing coolers",
    "bottled draught beer",
    "bottled beer",
    "draught beer",
    "hot drinks",
    "wine",
    "tap water",
    "bag take away box",
    "take away bag box",
}

CATEGORY_TYPE = (
    ("alcohol", ("beer", "wine", "alcohol", "lager", "spirit", "cocktail", "liquor")),
    ("dessert", ("dessert", "desserts", "sweet", "yogurt", "yoghurt", "ice cream", "pudding")),
    ("packaging", ("packaging", "takeaway", "take away", "bag", "container", "cutlery")),
    ("drink", ("drink", "drinks", "beverage", "beverages", "soda", "soft drink", "juice", "tea", "coffee", "water", "milk", "cooler", "coolers", "refreshing")),
)

NAME_TYPE = (
    ("alcohol", ("heineken", "pinot", "prosecco", "grigio", "toro loco", "beer", "wine", "lager", "ale", "cider", "birra", "moretti", "wusu")),
    ("dessert", ("yogurt", "yoghurt", "ice cream", "tiramisu", "cheesecake", "pudding")),
    ("packaging", ("take away box", "takeaway box", "bag / take away", "takeaway bag")),
    ("drink", ("7up", "7-up", "fanta", "coca cola", "coke", "pepsi", "sprite", "tap water", "sparkling water", "still water", "milk tea", "奶茶", "juice", "lemonade", "smoothie", "latte", "espresso", "cappuccino", "coffee", "tea")),
)


def _norm(text: str) -> str:
    raw = str(text or "").lower().replace("&", " ").replace("／", "/")
    out = []
    for ch in raw:
        out.append(ch if ch.isalnum() or ("\u4e00" <= ch <= "\u9fff") else " ")
    return " ".join("".join(out).split())


def type_from_categories(categories: list[str] | None) -> str | None:
    names = [_norm(name) for name in (categories or []) if name]
    if not names:
        return None
    for name in names:
        if name in SKIP_CATEGORY_NAMES:
            if "beer" in name or name == "wine":
                return "alcohol"
            if "bag" in name or "take away" in name:
                return "packaging"
            if name in ("dessert", "desserts"):
                return "dessert"
            return "drink"
    blob = " ".join(names)
    for kind, phrases in CATEGORY_TYPE:
        if any(phrase in blob for phrase in phrases):
            return kind
    return None


def type_from_name(name: str) -> str | None:
    text = _norm(name)
    if not text:
        return None
    for kind, phrases in NAME_TYPE:
        if any(_norm(phrase) in text for phrase in phrases):
            return kind
    return None


def skip_kitchen_item(name: str, categories: list[str] | None = None) -> bool:
    kind = type_from_categories(categories) or type_from_name(name)
    return kind in SKIP_TYPES
