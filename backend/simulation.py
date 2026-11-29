"""Memory Allocation Visualizer — simulation engine.

Every panel owns a heap of ``heap_slots`` word-sized cells. The array reserves
one contiguous block up front; the linked list mallocs a two-word block
(data + next pointer) per node, wherever a contiguous pair happens to be free.
"""

from __future__ import annotations

import random
import uuid
from typing import Any, Optional

HEAP_MIN, HEAP_MAX = 8, 48
MIN_CAPACITY = 4
DEMO_VALUES = (12, 27, 8, 41, 63)
MAX_LOG = 18


class SimulationError(Exception):
    """An operation the memory model refuses, with a human explanation."""


def _empty_slot(index: int) -> dict[str, Any]:
    return {"index": index, "state": "free", "role": None, "value": None, "owner": None}


def _largest_free_run(occupied: set[int], total: int) -> int:
    best = run = 0
    for i in range(total):
        if i in occupied:
            run = 0
        else:
            run += 1
            best = max(best, run)
    return best


class ArrayMemory:
    """Static allocation: one contiguous block, addressed by arithmetic."""

    kind = "array"

    def __init__(self, heap_slots: int, capacity: int) -> None:
        self.heap_slots = heap_slots
        self.capacity = capacity
        self.values: list[int] = []
        self.failures = 0

    # -- mutations ---------------------------------------------------------
    def _overflow(self) -> SimulationError:
        self.failures += 1
        return SimulationError(
            f"Static array is full ({len(self.values)}/{self.capacity} words). Its size was "
            "reserved when the block was created, so it cannot grow. Real code would allocate "
            "a bigger array and copy every element across."
        )

    def append(self, value: int) -> str:
        if len(self.values) >= self.capacity:
            raise self._overflow()
        self.values.append(value)
        return (
            f"Wrote {value} into word {hex(len(self.values) - 1)} — no allocator call, "
            "the space was already reserved."
        )

    def insert(self, index: int, value: int) -> str:
        if not 0 <= index <= len(self.values):
            raise SimulationError(f"Index {index} is outside 0…{len(self.values)}.")
        if len(self.values) >= self.capacity:
            raise self._overflow()
        self.values.insert(index, value)
        shifted = len(self.values) - index - 1
        return (
            f"Inserted {value} at [{index}]: {shifted} element(s) copied one word right — O(n) shift."
        )

    def remove(self, index: int) -> str:
        if not self.values:
            raise SimulationError("Nothing to remove — the array is empty.")
        if not 0 <= index < len(self.values):
            raise SimulationError(f"Index {index} is outside 0…{len(self.values) - 1}.")
        removed = self.values.pop(index)
        shifted = len(self.values) - index
        return f"Removed {removed} from [{index}]; {shifted} element(s) copied left — O(n) shift."

    def pop(self) -> str:
        if not self.values:
            raise SimulationError("Nothing to pop — the array is empty.")
        value = self.values.pop()
        return f"Popped {value} from the tail. The word stays reserved for this array."

    def access(self, index: int) -> dict[str, Any]:
        if not 0 <= index < len(self.values):
            raise SimulationError(
                f"The array holds {len(self.values)} element(s); index {index} is out of range."
            )
        return {
            "side": "array",
            "index": index,
            "value": self.values[index],
            "steps": 1,
            "addresses": [index],
            "detail": (
                f"Address = base + {index} × 1 word → one multiply-add, one memory read. "
                "The element is exactly where the arithmetic says it is."
            ),
        }

    # -- views -------------------------------------------------------------
    def slots(self) -> list[dict[str, Any]]:
        used = len(self.values)
        slots: list[dict[str, Any]] = []
        for i in range(self.heap_slots):
            slot = _empty_slot(i)
            if i < used:
                slot.update(state="used", role="data", value=self.values[i], owner="array")
            elif i < self.capacity:
                slot.update(state="reserved", role="reserved", owner="array")
            slots.append(slot)
        return slots

    def stats(self) -> dict[str, Any]:
        used = len(self.values)
        return {
            "elements": used,
            "capacity": self.capacity,
            "words_used": used,
            "block_words": self.capacity,
            "overhead_words": 0,
            "internal_waste": self.capacity - used,
            "free_words": self.heap_slots - self.capacity,
            "largest_free_run": self.heap_slots - self.capacity,
            "fragmentation_pct": 0,
            "avg_hops": 1,
            "max_elements": self.capacity,
            "utilization_pct": round(100 * used / self.capacity) if self.capacity else 0,
            "failures": self.failures,
        }


class LinkedListMemory:
    """Dynamic allocation: each node grabs a 2-word block (data + next pointer)."""

    kind = "list"

    def __init__(self, heap_slots: int, rng: random.Random) -> None:
        self.heap_slots = heap_slots
        self.rng = rng
        self.nodes: dict[int, dict[str, Any]] = {}
        self.head: Optional[int] = None
        self.failures = 0

    # -- helpers -----------------------------------------------------------
    def _occupied(self) -> set[int]:
        occ: set[int] = set()
        for addr in self.nodes:
            occ.add(addr)
            occ.add(addr + 1)
        return occ

    def _reserve_block(self) -> int:
        occ = self._occupied()
        candidates = [
            a for a in range(self.heap_slots - 1) if a not in occ and (a + 1) not in occ
        ]
        if not candidates:
            self.failures += 1
            free_words = self.heap_slots - len(occ)
            raise SimulationError(
                f"Heap exhausted: {free_words} free word(s) left, but no 2-word block is "
                "contiguous. This is external fragmentation — the memory exists, just not in "
                "the right shape. Real allocators would fail the same way."
            )
        return self.rng.choice(candidates)

    def chain(self) -> list[int]:
        order: list[int] = []
        seen: set[int] = set()
        addr = self.head
        while addr is not None and addr in self.nodes and addr not in seen:
            order.append(addr)
            seen.add(addr)
            addr = self.nodes[addr]["next"]
        return order

    # -- mutations ---------------------------------------------------------
    def insert(self, index: int, value: int) -> str:
        count = len(self.nodes)
        if not 0 <= index <= count:
            raise SimulationError(f"Index {index} is outside 0…{count}.")
        addr = self._reserve_block()
        self.nodes[addr] = {"value": value, "next": None}
        if index == 0:
            self.nodes[addr]["next"] = self.head
            self.head = addr
        else:
            prev = self.chain()[index - 1]
            self.nodes[addr]["next"] = self.nodes[prev]["next"]
            self.nodes[prev]["next"] = addr
        return (
            f"malloc → {value} landed at word {hex(addr)} (+1 word for its next pointer). "
            "Anywhere free works; the links, not the addresses, keep the order."
        )

    def remove(self, index: int) -> str:
        order = self.chain()
        if not order:
            raise SimulationError("Nothing to remove — the list is empty.")
        if not 0 <= index < len(order):
            raise SimulationError(f"Index {index} is outside 0…{len(order) - 1}.")
        addr = order[index]
        if index == 0:
            self.head = self.nodes[addr]["next"]
        else:
            prev = order[index - 1]
            self.nodes[prev]["next"] = self.nodes[addr]["next"]
        value = self.nodes.pop(addr)["value"]
        return (
            f"free(node @ word {hex(addr)}) → 2 words returned to the heap. "
            "The gap stays where it is; nothing shifted."
        )

    def access(self, index: int) -> dict[str, Any]:
        order = self.chain()
        if not 0 <= index < len(order):
            raise SimulationError(
                f"The list holds {len(order)} node(s); index {index} is out of range."
            )
        return {
            "side": "list",
            "index": index,
            "value": self.nodes[order[index]]["value"],
            "steps": index + 1,
            "addresses": order[: index + 1],
            "detail": (
                f"Walked {index + 1} node(s) from head, following {index} next-pointer(s). "
                "Each hop is a dependent load from a scattered address — no arithmetic shortcut."
            ),
        }

    # -- views -------------------------------------------------------------
    def slots(self) -> list[dict[str, Any]]:
        slots = [_empty_slot(i) for i in range(self.heap_slots)]
        for addr, node in self.nodes.items():
            slots[addr].update(
                state="used", role="data", value=node["value"], owner="list"
            )
            slots[addr + 1].update(
                state="used", role="next", value=node["next"], owner="list"
            )
        return slots

    def stats(self) -> dict[str, Any]:
        n = len(self.nodes)
        occ = self._occupied()
        free_words = self.heap_slots - len(occ)
        largest = _largest_free_run(occ, self.heap_slots)
        fragmentation = round(100 * (1 - largest / free_words)) if free_words else 0
        avg_hops = round(sum(range(1, n + 1)) / n, 1) if n else 0
        max_elements = self.heap_slots // 2
        return {
            "elements": n,
            "capacity": self.heap_slots // 2,
            "words_used": len(occ),
            "block_words": len(occ),
            "overhead_words": n,
            "internal_waste": 0,
            "free_words": free_words,
            "largest_free_run": largest,
            "fragmentation_pct": fragmentation,
            "avg_hops": avg_hops,
            "max_elements": max_elements,
            "utilization_pct": round(100 * len(occ) / self.heap_slots) if self.heap_slots else 0,
            "failures": self.failures,
        }


class Session:
    """A live simulation with one array and one linked list sharing equal heaps."""

    def __init__(
        self,
        heap_slots: int = 24,
        array_capacity: int = 12,
        warm_start: bool = True,
        seed: Optional[int] = None,
    ) -> None:
        self.id = uuid.uuid4().hex[:10]
        self.heap_slots = heap_slots
        self.rng = random.Random(seed if seed is not None else random.randrange(1 << 30))
        self.array = ArrayMemory(heap_slots, array_capacity)
        self.linked = LinkedListMemory(heap_slots, self.rng)
        self.log: list[dict[str, Any]] = []
        self._seq = 0
        if warm_start:
            self._warm_start()

    # -- logging -----------------------------------------------------------
    def _log(self, side: str, text: str, ok: bool = True) -> None:
        self._seq += 1
        self.log.append({"id": self._seq, "side": side, "text": text, "ok": ok})
        del self.log[:-MAX_LOG]

    def _warm_start(self) -> None:
        stored = 0
        for value in DEMO_VALUES:
            try:
                self.array.append(value)
                self.linked.insert(len(self.linked.nodes), value)
                stored += 1
            except SimulationError:
                break
        self._log(
            "system",
            f"Session started: {stored} values written to both sides. "
            f"Array reserved {self.array.capacity} words up front; list grows 2 words at a time.",
            ok=True,
        )

    # -- actions -----------------------------------------------------------
    def act(
        self, side: str, action: str, index: Optional[int], value: Optional[int]
    ) -> dict[str, Any]:
        if side == "system":
            if action == "clear":
                self.array.values.clear()
                self.linked.nodes.clear()
                self.linked.head = None
                self._log("system", "Cleared both panels — every word is free again.", ok=True)
                return self.snapshot()
            raise SimulationError(f"Unknown system action '{action}'.")

        mem = self.array if side == "array" else self.linked
        val = value if value is not None else self.rng.randint(10, 99)
        try:
            if action == "append":
                msg = (
                    mem.append(val)
                    if side == "array"
                    else mem.insert(len(mem.nodes), val)  # type: ignore[union-attr]
                )
            elif action == "insert":
                if index is None:
                    raise SimulationError("Give an index for the insert (0…size is allowed).")
                msg = mem.insert(index, val)
            elif action == "remove":
                if index is None:
                    raise SimulationError("Give an index for the remove.")
                msg = mem.remove(index)
            elif action == "pop":
                if side != "array":
                    raise SimulationError(
                        "The list has no index-free pop — remove a specific node instead."
                    )
                msg = mem.pop()  # type: ignore[union-attr]
            else:
                raise SimulationError(f"Unknown action '{action}'.")
        except SimulationError as exc:
            self._log(side, str(exc), ok=False)
            raise
        self._log(side, msg, ok=True)
        return self.snapshot()

    def stress(self, ops: int = 10) -> dict[str, Any]:
        tally = {"array": [0, 0], "list": [0, 0]}
        for _ in range(ops):
            self._random_op("array", tally)
            self._random_op("list", tally)
        self._log(
            "system",
            f"Random workload: array {tally['array'][0]} ok / {tally['array'][1]} refused · "
            f"list {tally['list'][0]} ok / {tally['list'][1]} refused.",
            ok=True,
        )
        return self.snapshot()

    def _random_op(self, side: str, tally: dict[str, list[int]]) -> None:
        mem = self.array if side == "array" else self.linked
        n = len(mem.values) if side == "array" else len(mem.nodes)  # type: ignore[union-attr]
        roll = self.rng.random()
        try:
            if roll < 0.45:
                value = self.rng.randint(10, 99)
                if side == "array":
                    self.array.append(value)
                else:
                    self.linked.insert(n, value)
            elif roll < 0.8:
                idx = self.rng.randint(0, n)
                value = self.rng.randint(10, 99)
                if side == "array":
                    self.array.insert(idx, value)
                else:
                    self.linked.insert(idx, value)
            elif n:
                idx = self.rng.randint(0, n - 1)
                if side == "array":
                    self.array.remove(idx)
                else:
                    self.linked.remove(idx)
            else:
                return
            tally[side][0] += 1
        except SimulationError:
            tally[side][1] += 1

    # -- serialization -----------------------------------------------------
    def snapshot(self) -> dict[str, Any]:
        order = self.linked.chain()
        rank = {addr: i for i, addr in enumerate(order)}
        nodes = [
            {
                "addr": addr,
                "value": node["value"],
                "next": node["next"],
                "order": rank[addr],
            }
            for addr, node in sorted(self.linked.nodes.items())
        ]
        return {
            "id": self.id,
            "heap_slots": self.heap_slots,
            "array": {
                "values": list(self.array.values),
                "slots": self.array.slots(),
                "stats": self.array.stats(),
            },
            "list": {
                "nodes": nodes,
                "chain": order,
                "head": self.linked.head,
                "slots": self.linked.slots(),
                "stats": self.linked.stats(),
            },
            "log": list(self.log),
        }
