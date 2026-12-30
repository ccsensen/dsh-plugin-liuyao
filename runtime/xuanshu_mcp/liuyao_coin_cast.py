"""Auditable three-coin and manual-line traces for Liuyao.

No chart is calculated or persisted here. Y-AGENT-01C binds a validated trace
to an immutable question and chart snapshot.
"""

from __future__ import annotations

import hashlib
import secrets
from collections.abc import Callable, Sequence
from typing import Annotated, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator

TRACE_SCHEMA = "liuyao_casting_trace_v1"
COIN_CONVENTION: Literal["heads_3_tails_2_v1"] = "heads_3_tails_2_v1"
SERVER_ALGORITHM: Literal["liuyao_three_coins_sha256_counter_v1"] = (
    "liuyao_three_coins_sha256_counter_v1"
)
MANUAL_COIN_ALGORITHM: Literal["manual_three_coin_faces_v1"] = "manual_three_coin_faces_v1"
MANUAL_LINE_ALGORITHM: Literal["manual_line_values_v1"] = "manual_line_values_v1"
LINE_ORDER: Literal["bottom_to_top_initial_to_upper"] = "bottom_to_top_initial_to_upper"
DOMAIN = b"xuanshu-liuyao/three-coins/sha256-counter/v1\x00"
ENTROPY_BYTES = 32

CoinFace = Literal["heads", "tails"]
BinaryLine = Annotated[int, Field(ge=0, le=1)]
LineValue = Annotated[int, Field(ge=6, le=9)]


class FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SamplingMaterial(FrozenModel):
    algorithm: Literal["liuyao_three_coins_sha256_counter_v1"] = SERVER_ALGORITHM
    entropy_hex: str = Field(pattern=r"^[0-9a-f]{64}$")
    entropy_bits: Literal[256] = 256
    domain_hex: str = DOMAIN.hex()
    counter_encoding: Literal["uint32_big_endian"] = "uint32_big_endian"
    digest_bit_order: Literal["byte_msb_first"] = "byte_msb_first"
    bit_to_face: Literal["0=tails,1=heads"] = "0=tails,1=heads"


class ThrowRecord(FrozenModel):
    position: Annotated[int, Field(ge=1, le=6)]
    position_name: Literal["initial", "second", "third", "fourth", "fifth", "upper"]
    coin_faces: tuple[CoinFace, CoinFace, CoinFace] | None
    coin_values: tuple[Literal[2, 3], Literal[2, 3], Literal[2, 3]] | None
    value_sum: LineValue
    line_value: LineValue
    polarity: Literal["yin", "yang"]
    age: Literal["old", "young"]
    moving: bool

    @model_validator(mode="after")
    def fields_are_consistent(self) -> ThrowRecord:
        if (self.coin_faces is None) != (self.coin_values is None):
            raise ValueError("硬币面和数值必须同时存在或同时缺失")
        if self.coin_faces is not None and self.coin_values is not None:
            expected_values = tuple(3 if face == "heads" else 2 for face in self.coin_faces)
            if self.coin_values != expected_values or sum(self.coin_values) != self.value_sum:
                raise ValueError("硬币面、硬币数值与和值不一致")
        if self.value_sum != self.line_value:
            raise ValueError("三枚硬币和值必须直接映射为6/7/8/9")
        expected = LINE_MEANINGS[self.line_value]
        if (self.polarity, self.age, self.moving) != expected:
            raise ValueError("爻值与老少阴阳或动静不一致")
        return self


class CastingTrace(FrozenModel):
    schema_version: Literal["liuyao_casting_trace_v1"] = "liuyao_casting_trace_v1"
    source: Literal["manual_coin_faces", "manual_line_values", "server_sample"]
    algorithm: Literal[
        "manual_three_coin_faces_v1",
        "manual_line_values_v1",
        "liuyao_three_coins_sha256_counter_v1",
    ]
    convention: Literal["heads_3_tails_2_v1", "line_values_6_7_8_9_v1"]
    line_order: Literal["bottom_to_top_initial_to_upper"] = LINE_ORDER
    throws: tuple[ThrowRecord, ...]
    line_values: tuple[LineValue, ...]
    base_line_bits: tuple[BinaryLine, ...]
    changed_line_bits: tuple[BinaryLine, ...]
    moving_positions: tuple[Annotated[int, Field(ge=1, le=6)], ...]
    sampling_material: SamplingMaterial | None = None

    @model_validator(mode="after")
    def trace_is_consistent(self) -> CastingTrace:
        if len(self.throws) != 6:
            raise ValueError("必须从初爻到上爻记录恰好六次")
        if tuple(item.position for item in self.throws) != (1, 2, 3, 4, 5, 6):
            raise ValueError("六次记录必须按初爻到上爻连续排列")
        expected_names = ("initial", "second", "third", "fourth", "fifth", "upper")
        if tuple(item.position_name for item in self.throws) != expected_names:
            raise ValueError("爻位名称与初爻到上爻顺序不一致")
        if len(self.line_values) != 6 or tuple(item.line_value for item in self.throws) != tuple(
            self.line_values
        ):
            raise ValueError("六次记录与爻值投影不一致")
        base, changed, moving = projections_from_line_values(self.line_values)
        if tuple(self.base_line_bits) != base or tuple(self.changed_line_bits) != changed:
            raise ValueError("爻值与本卦/变卦阴阳投影不一致")
        if tuple(self.moving_positions) != moving:
            raise ValueError("爻值与动爻位置不一致")
        if line_values_from_projections(self.base_line_bits, self.changed_line_bits) != tuple(
            self.line_values
        ):
            raise ValueError("本卦/变卦投影不能反向还原爻值")
        if self.source == "manual_line_values":
            if self.algorithm != MANUAL_LINE_ALGORITHM or self.sampling_material is not None:
                raise ValueError("手工爻值不能带服务端抽样材料")
            if any(item.coin_faces is not None for item in self.throws):
                raise ValueError("手工6/7/8/9不得伪造三枚硬币面")
        elif self.source == "manual_coin_faces":
            if self.algorithm != MANUAL_COIN_ALGORITHM or self.sampling_material is not None:
                raise ValueError("手工硬币记录不能带服务端抽样材料")
            if any(item.coin_faces is None for item in self.throws):
                raise ValueError("手工硬币记录必须保存全部18个原始面")
        else:
            if self.algorithm != SERVER_ALGORITHM or self.sampling_material is None:
                raise ValueError("服务端抽样必须保存具名算法和原始随机材料")
            if any(item.coin_faces is None for item in self.throws):
                raise ValueError("服务端抽样必须保存全部18个派生面")
        return self


LINE_MEANINGS: dict[int, tuple[Literal["yin", "yang"], Literal["old", "young"], bool]] = {
    6: ("yin", "old", True),
    7: ("yang", "young", False),
    8: ("yin", "young", False),
    9: ("yang", "old", True),
}
PositionName = Literal["initial", "second", "third", "fourth", "fifth", "upper"]
POSITION_NAMES: tuple[PositionName, ...] = (
    "initial",
    "second",
    "third",
    "fourth",
    "fifth",
    "upper",
)


def projections_from_line_values(
    values: Sequence[int],
) -> tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]]:
    """Map 6/7/8/9 to bottom-up original and changed yin/yang bits."""

    checked = _validate_line_values(values)
    base = tuple(value % 2 for value in checked)
    changed = tuple(bit ^ (value in (6, 9)) for bit, value in zip(base, checked, strict=True))
    moving = tuple(index for index, value in enumerate(checked, start=1) if value in (6, 9))
    return base, tuple(int(bit) for bit in changed), moving


def line_values_from_projections(
    base: Sequence[int], changed: Sequence[int]
) -> tuple[int, ...]:
    """Reconstruct 6/7/8/9 from bottom-up original and changed line bits."""

    if len(base) != 6 or len(changed) != 6:
        raise ValueError("本卦和变卦投影都必须恰好包含六爻")
    if any(type(bit) is not int or bit not in (0, 1) for bit in (*base, *changed)):
        raise ValueError("本卦和变卦投影只能使用0阴1阳")
    mapping = {(0, 1): 6, (1, 1): 7, (0, 0): 8, (1, 0): 9}
    return tuple(mapping[pair] for pair in zip(base, changed, strict=True))


def manual_coin_trace(throws: Sequence[Sequence[str]]) -> CastingTrace:
    """Record six explicit three-coin throws without replacing the user's faces."""

    if len(throws) != 6:
        raise ValueError("必须从初爻到上爻提供恰好六次投掷")
    records = tuple(_record_from_faces(index, faces) for index, faces in enumerate(throws, 1))
    return _build_trace("manual_coin_faces", MANUAL_COIN_ALGORITHM, records, None)


def manual_line_trace(values: Sequence[int]) -> CastingTrace:
    """Record six supplied 6/7/8/9 values without inventing coin faces."""

    checked = _validate_line_values(values)
    records = tuple(_record_from_value(index, value) for index, value in enumerate(checked, 1))
    return _build_trace("manual_line_values", MANUAL_LINE_ALGORITHM, records, None)


def sample_server_three_coins(
    *, entropy_source: Callable[[int], bytes] = secrets.token_bytes
) -> CastingTrace:
    """Generate and retain 256 bits, then deterministically derive all 18 faces."""

    entropy = entropy_source(ENTROPY_BYTES)
    if not isinstance(entropy, bytes) or len(entropy) != ENTROPY_BYTES:
        raise ValueError("服务端随机源必须返回恰好32字节")
    return replay_server_three_coins(entropy.hex())


def replay_server_three_coins(entropy_hex: str) -> CastingTrace:
    """Replay a server sample exactly from its saved lowercase entropy hex."""

    material = SamplingMaterial(entropy_hex=entropy_hex)
    entropy = bytes.fromhex(material.entropy_hex)
    bits: list[int] = []
    counter = 0
    while len(bits) < 18:
        block = hashlib.sha256(DOMAIN + entropy + counter.to_bytes(4, "big")).digest()
        bits.extend((byte >> shift) & 1 for byte in block for shift in range(7, -1, -1))
        counter += 1
    faces = tuple("heads" if bit else "tails" for bit in bits[:18])
    throws = tuple(
        cast(tuple[CoinFace, CoinFace, CoinFace], faces[start : start + 3])
        for start in range(0, 18, 3)
    )
    records = tuple(_record_from_faces(index, group) for index, group in enumerate(throws, 1))
    return _build_trace("server_sample", SERVER_ALGORITHM, records, material)


def _validate_line_values(values: Sequence[int]) -> tuple[int, ...]:
    if len(values) != 6:
        raise ValueError("必须从初爻到上爻提供恰好六个爻值")
    if any(type(value) is not int or value not in LINE_MEANINGS for value in values):
        raise ValueError("爻值只能是整数6、7、8、9")
    return tuple(values)


def _record_from_faces(position: int, faces: Sequence[str]) -> ThrowRecord:
    if len(faces) != 3 or any(face not in ("heads", "tails") for face in faces):
        raise ValueError("每次投掷必须保存三枚heads/tails原始面")
    typed_faces = cast(tuple[CoinFace, CoinFace, CoinFace], tuple(faces))
    values = cast(
        tuple[Literal[2, 3], Literal[2, 3], Literal[2, 3]],
        tuple(3 if face == "heads" else 2 for face in typed_faces),
    )
    return _make_record(position, sum(values), typed_faces, values)


def _record_from_value(position: int, value: int) -> ThrowRecord:
    return _make_record(position, value, None, None)


def _make_record(
    position: int,
    value: int,
    faces: tuple[CoinFace, CoinFace, CoinFace] | None,
    coin_values: tuple[Literal[2, 3], Literal[2, 3], Literal[2, 3]] | None,
) -> ThrowRecord:
    polarity, age, moving = LINE_MEANINGS[value]
    return ThrowRecord(
        position=position,
        position_name=POSITION_NAMES[position - 1],
        coin_faces=faces,
        coin_values=coin_values,
        value_sum=value,
        line_value=value,
        polarity=polarity,
        age=age,
        moving=moving,
    )


def _build_trace(
    source: Literal["manual_coin_faces", "manual_line_values", "server_sample"],
    algorithm: Literal[
        "manual_three_coin_faces_v1",
        "manual_line_values_v1",
        "liuyao_three_coins_sha256_counter_v1",
    ],
    records: tuple[ThrowRecord, ...],
    material: SamplingMaterial | None,
) -> CastingTrace:
    values = tuple(record.line_value for record in records)
    base, changed, moving = projections_from_line_values(values)
    return CastingTrace(
        source=source,
        algorithm=algorithm,
        convention=(
            "line_values_6_7_8_9_v1" if source == "manual_line_values" else COIN_CONVENTION
        ),
        throws=records,
        line_values=values,
        base_line_bits=base,
        changed_line_bits=changed,
        moving_positions=moving,
        sampling_material=material,
    )
