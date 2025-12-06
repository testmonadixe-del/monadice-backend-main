import requests

# Basic symbol → validation list (CryptoCompare accepts all major symbols directly)
SUPPORTED_SYMBOLS = {
    # 🟦 Tier 1 — Blue Chips
    "BTC", "ETH", "BNB", "SOL", "USDT", "USDC",

    # 🟪 Tier 2 — Major Altcoins
    "XRP", "ADA", "DOGE", "AVAX", "DOT", "TON", "TRX",
    "MATIC", "LINK", "LTC", "BCH", "ATOM", "ETC",

    # 🟧 Tier 3 — High Volume & Ecosystem Leaders
    "APT", "SUI", "ARB", "OP", "FIL", "ICP", "HBAR",
    "NEAR", "FTM", "VET", "EGLD", "ALGO", "AAVE",

    # 🟨 Tier 4 — Stablecoins
    "DAI", "TUSD", "FDUSD", "FRAX", "USDD",

    # 🟩 Tier 5 — Extremely Popular Meme Coins
    "SHIB", "PEPE", "WIF", "BONK", "FLOKI", "DOG", "BABYDOGE",

    # 🟥 Tier 6 — Most Hyped / Narrative Tokens
    "INJ", "RNDR", "RUNE", "PYTH", "SEI", "JUP",
    "KAS", "BEAM", "TIA", "MOVR", "MINA",

    # 🟦 Tier 7 — L2 & Modular Ecosystem Favorites
    "MANTA", "STRK", "ZKS", "METIS", "CELO",

    # 🟪 Tier 8 — GameFi / Web3 Native Popular Tokens
    "AXS", "SAND", "MANA", "GALA", "ILV",
    
    # 🟧 Tier 9 — RWA / DePin / AI Leaders
    "ONDO", "RNDR", "WLD", "OCEAN", "FET", "AGIX", "NMR",

    # 🟩 Tier 10 — Special (Because You Use These)
    "MONAD", "MOCA", "UNI", "DYDX", "TIA"
}


def get_crypto_price_usd(symbol: str) -> float:
    """
    Fetches live USD price of a crypto asset using CryptoCompare.
    No API key required.
    Example: get_crypto_price_usd("ETH") → 3575.22
    """
    sym = symbol.upper()

    if sym not in SUPPORTED_SYMBOLS:
        raise ValueError(f"Unsupported symbol: {sym}")

    url = f"https://min-api.cryptocompare.com/data/price?fsym={sym}&tsyms=USD"

    try:
        response = requests.get(url, timeout=5)
        data = response.json()

        if "USD" not in data:
            raise Exception(f"Unexpected API response: {data}")

        return float(data["USD"])

    except Exception as e:
        raise Exception(f"CryptoCompare API error: {str(e)}")