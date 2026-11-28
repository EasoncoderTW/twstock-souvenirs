"""費用試算 + 預留（停用）的券商下單 API。

重要：本模組只做「試算」與「介面預留」。真實下單預設關閉，
LIVE_TRADING_ENABLED 為 False，任何下單呼叫都會直接丟出例外。
"""
from dataclasses import dataclass

FEE_RATE = 0.001425   # 手續費
TAX_RATE = 0.003      # 證交稅（賣出，一般股票）
MIN_FEE = 20          # 整股最低手續費（零股券商常為 1 元，可調）


@dataclass
class Estimate:
    side: str
    shares: int
    price: float
    gross: float
    fee: int
    tax: int
    net: float   # buy: 預估扣款(正數)；sell: 預估返還(正數)

    @property
    def label(self):
        return "預估扣款" if self.side == "buy" else "預估返還"


DEFAULT_SETTINGS = {
    "fee_rate": FEE_RATE,      # 手續費率
    "fee_discount": 1.0,       # 券商折數（0.28 = 2.8 折）
    "min_fee": MIN_FEE,        # 整股最低手續費
    "odd_min_fee": 1,          # 零股（不足 1000 股）最低手續費
    "tax_rate": TAX_RATE,      # 賣出證交稅率（一般股票 0.003，ETF 0.001）
}


def estimate(side, shares, price, s=None):
    s = {**DEFAULT_SETTINGS, **(s or {})}
    gross = shares * price
    floor = s["min_fee"] if shares >= 1000 else s["odd_min_fee"]
    fee = int(max(floor, round(gross * s["fee_rate"] * s["fee_discount"]))) if shares > 0 else 0
    tax = int(round(gross * s["tax_rate"])) if side == "sell" else 0
    net = gross + fee if side == "buy" else gross - fee - tax
    return Estimate(side, shares, price, gross, fee, tax, net)


# ---------------------------------------------------------------- 預留下單 API（停用）
LIVE_TRADING_ENABLED = False  # 預設關閉；MVP 不會、也不應該改成 True


class TradingDisabledError(RuntimeError):
    pass


class BrokerAPI:
    """券商 API 抽象介面。日後接 Fubon / Shioaji / 元大 等實作此類別。"""

    def place_order(self, code, side, shares, price=None):
        raise NotImplementedError

    def cancel_order(self, order_id):
        raise NotImplementedError

    def get_positions(self):
        raise NotImplementedError


class DisabledBroker(BrokerAPI):
    """預設使用的實作：所有動作一律拒絕。"""

    def _deny(self, *a, **k):
        raise TradingDisabledError("真實下單功能已停用（trading.LIVE_TRADING_ENABLED=False）")

    place_order = cancel_order = get_positions = _deny


def get_broker() -> BrokerAPI:
    if not LIVE_TRADING_ENABLED:
        return DisabledBroker()
    raise NotImplementedError("尚未實作任何券商 API")
