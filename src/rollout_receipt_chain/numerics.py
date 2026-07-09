"""Numerics for logprob drift and train-safety."""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass


FLOAT32_LOG_RATIO_OVERFLOW = 88.0


def _as_float32(x: float) -> float:
    return struct.unpack("f", struct.pack("f", x))[0]


def log_importance_ratio(trainer_logprob: float, inference_logprob: float) -> float:
    return trainer_logprob - inference_logprob


def importance_ratio(trainer_logprob: float, inference_logprob: float) -> float:
    return _as_float32(math.exp(log_importance_ratio(trainer_logprob, inference_logprob)))


def ratio_overflows(trainer_logprob: float, inference_logprob: float) -> bool:
    lr = log_importance_ratio(trainer_logprob, inference_logprob)
    return lr > FLOAT32_LOG_RATIO_OVERFLOW or not math.isfinite(
        importance_ratio(trainer_logprob, inference_logprob)
    )


def masked_pg_nan(trainer_logprob: float, inference_logprob: float, *, in_loss_mask: bool) -> bool:
    if in_loss_mask:
        return False
    ratio = importance_ratio(trainer_logprob, inference_logprob)
    if not math.isinf(ratio):
        return False
    return math.isnan(_as_float32(0.0 * ratio))


def json_safe_float(value: float) -> float | str:
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    if math.isnan(value):
        return "nan"
    return value


@dataclass
class TokenVerdict:
    token_id: int
    log_ratio: float
    ratio: float | str
    overflows: bool
    masked_nan: bool

    def to_dict(self) -> dict:
        return {
            "token_id": self.token_id,
            "log_ratio": self.log_ratio,
            "ratio": json_safe_float(self.ratio) if isinstance(self.ratio, float) else self.ratio,
            "overflows": self.overflows,
            "masked_nan": self.masked_nan,
        }


def score_token(token_id: int, trainer_logprob: float, rollout_logprob: float, *, in_loss_mask: bool) -> TokenVerdict:
    lr = log_importance_ratio(trainer_logprob, rollout_logprob)
    ratio = importance_ratio(trainer_logprob, rollout_logprob)
    return TokenVerdict(
        token_id=token_id,
        log_ratio=lr,
        ratio=ratio,
        overflows=ratio_overflows(trainer_logprob, rollout_logprob),
        masked_nan=masked_pg_nan(trainer_logprob, rollout_logprob, in_loss_mask=in_loss_mask),
    )
