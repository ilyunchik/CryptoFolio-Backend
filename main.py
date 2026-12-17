import asyncio
import re
import time
from contextlib import asynccontextmanager
from decimal import Decimal

import httpx
from cachetools import TTLCache
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


@asynccontextmanager
async def lifespan(app):
    async with httpx.AsyncClient(timeout=9, headers={"User-Agent": "CryptoFolio/1.0"}) as client:
        app.state.http = client
        yield


app = FastAPI(title="CryptoFolio", lifespan=lifespan)
balances = TTLCache(256, ttl=45)
quotes = TTLCache(1, ttl=120)
market_lock = asyncio.Lock()
contracts = {
    "ETH": ("0xdAC17F958D2ee523a2206206994597C13D831ec7",
            "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", 6),
    "BNB": ("0x55d398326f99059fF775485246999027B3197955",
            "0x8AC76a51cc950d9822D68b83fE1Ad97B32Cd580d", 18),
    "SOL": ("Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
            "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", 6)
}
nodes = {"ETH": "https://ethereum-rpc.publicnode.com",
         "BNB": "https://bsc-rpc.publicnode.com",
         "SOL": "https://api.mainnet-beta.solana.com"}
symbols = ("BTC", "ETH", "BNB", "SOL", "USDT", "USDC")


class Wallet(BaseModel):
    address: str = Field(min_length=26, max_length=90)


def networks(address):
    if re.fullmatch("0x[0-9a-fA-F]{40}", address):
        return ["ETH", "BNB"]
    if re.fullmatch("bc1[ac-hj-np-z02-9]{11,87}", address):
        return ["BTC"]
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    if all(c in alphabet for c in address):
        number = 0
        for c in address:
            number = number * 58 + alphabet.index(c)
        size = (number.bit_length() + 7) // 8 + len(address) - len(address.lstrip("1"))
        if size == 32:
            return ["SOL"]
        if size == 25 and address.startswith(("1", "3")):
            return ["BTC"]
    raise HTTPException(422, "Проверьте публичный адрес BTC, EVM или Solana")


async def get(url):
    return (await app.state.http.get(url)).raise_for_status().json()


async def rpc(chain, method, params):
    res = await app.state.http.post(nodes[chain], json={
        "jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    return res.raise_for_status().json()["result"]


async def amount(chain, address, symbol):
    if chain == "BTC":
        data = (await get("https://blockstream.info/api/address/" + address))["chain_stats"]
        return Decimal(data["funded_txo_sum"] - data["spent_txo_sum"]) / 10**8
    if symbol == chain:
        if chain == "SOL":
            return Decimal((await rpc(chain, "getBalance", [address]))["value"]) / 10**9
        return Decimal(int(await rpc(chain, "eth_getBalance", [address, "latest"]), 16)) / 10**18
    token = contracts[chain][int(symbol == "USDC")]
    if chain == "SOL":
        accounts = await rpc(chain, "getTokenAccountsByOwner",
                             [address, {"mint": token}, {"encoding": "jsonParsed"}])
        return sum(Decimal(row["account"]["data"]["parsed"]["info"]["tokenAmount"]["amount"])
                   for row in accounts["value"]) / Decimal(10**6)
    call = {"to": token, "data": "0x70a08231" + address[2:].zfill(64)}
    return Decimal(int(await rpc(chain, "eth_call", [call, "latest"]), 16)) / 10**contracts[chain][2]


async def kraken(symbol):
    pair = ("XBT" if symbol == "BTC" else symbol) + "USD"
    result = (await get("https://api.kraken.com/0/public/OHLC?pair=" + pair + "&interval=60"))["result"]
    candles = next(v for k, v in result.items() if k != "last")
    prices = [float(row[4]) for row in candles[-169:]]
    return {"price": prices[-1], "history": prices}


@app.get("/market")
async def market():
    async with market_lock:
        if "usd" in quotes:
            return quotes["usd"]
        try:
            rows = await get("https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd"
                             "&ids=bitcoin,ethereum,solana,binancecoin,tether,usd-coin&sparkline=true")
            data = {r["symbol"].upper(): {"price": float(r["current_price"]),
                    "history": r["sparkline_in_7d"]["price"] + [r["current_price"]]} for r in rows}
        except (httpx.HTTPError, ValueError, TypeError, KeyError):
            data = {}
        missing = [s for s in symbols if s not in data]
        fallback = await asyncio.gather(*(kraken(s) for s in missing), return_exceptions=True)
        data.update({s: r for s, r in zip(missing, fallback) if isinstance(r, dict)})
        if not data:
            raise HTTPException(503, "Нет котировок")
        quotes["usd"] = data
        return data


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/portfolio")
async def portfolio(wallet: Wallet):
    addr = wallet.address
    chains = networks(addr)
    if addr in balances:
        return balances[addr]
    pairs = [(c, s) for c in chains for s in ([c] if c == "BTC" else [c, "USDT", "USDC"])]
    values, rates = await asyncio.gather(
        asyncio.gather(*(amount(c, addr, s) for c, s in pairs), return_exceptions=True), market())
    assets, errors = [], []
    total = Decimal(0)
    for (chain, symbol), value in zip(pairs, values):
        if isinstance(value, Exception):
            errors.append(chain + "/" + symbol)
            continue
        if value == 0:
            continue
        price = rates.get(symbol, {}).get("price")
        usd = value * Decimal(str(price)) if price else None
        if usd is None:
            errors.append(symbol + "/USD")
        else:
            total += usd
        assets.append(dict(chain=chain, symbol=symbol, amount=str(value), usd=usd))
    if all(isinstance(v, Exception) for v in values):
        raise HTTPException(503, "Нет ответа сети или адрес некорректен")
    result = dict(assets=assets, errors=errors, total=None if errors else total,
                  updated=int(time.time()), chains=chains)
    if not errors:
        balances[addr] = result
    return result

# Candle duration in minutes, number of intervals to display.
periods = {"1h": (1, 60), "4h": (1, 240), "1d": (5, 288),
           "7d": (60, 168), "1m": (240, 180), "1y": (1440, 365)}
history_cache = TTLCache(36, ttl=60)


@app.get("/history/{symbol}/{period}")
async def history(symbol: str, period: str):
    if symbol not in symbols or period not in periods:
        raise HTTPException(404, "Неизвестный актив или период")
    minutes, count = periods[period]
    key = (symbol, minutes)
    if key not in history_cache:
        pair = ("XBT" if symbol == "BTC" else symbol) + "USD"
        try:
            result = (await get(f"https://api.kraken.com/0/public/OHLC?pair={pair}&interval={minutes}"))["result"]
            candles = next(v for k, v in result.items() if k != "last")
            rows = [[int(row[0]), float(row[4])] for row in candles]
            if len(rows) < count + 1 or any(p <= 0 for _, p in rows):
                raise ValueError()
            history_cache[key] = rows
        except (httpx.HTTPError, ValueError, LookupError, TypeError, StopIteration):
            raise HTTPException(503, "История Kraken недоступна") from None
    rows = history_cache[key][-count-1:]
    start, end = rows[0][1], rows[-1][1]
    return {"points": rows, "change": end - start, "percent": 100 * (end - start) / start}

