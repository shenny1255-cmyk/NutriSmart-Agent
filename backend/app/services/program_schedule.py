"""Calendar arithmetic for user-selected check-in periods; legacy programs keep their 28-day months."""
from datetime import timedelta


def split_periods(months: int, count: int) -> list[int]:
    if not 1 <= months <= 12:
        raise ValueError('Thời gian lộ trình phải từ 1 đến 12 tháng.')
    days = months * 30
    if not months <= count <= days // 7:
        raise ValueError(f'Số đợt phải từ {months} đến {days // 7}; mỗi đợt 7–30 ngày.')
    base, extra = divmod(days, count)
    return [base + (i < extra) for i in range(count)]


def period_lengths(series) -> list[int]:
    return list(getattr(series, 'period_days', None) or [14] * (int(series.duration_months) * 2))


def period_start(series, number):
    return series.started_at + timedelta(days=sum(period_lengths(series)[:number - 1]))
