# Memory Allocation Visualizer

A full-stack simulation that shows what a static array and a dynamic linked list actually cost in memory. Both structures allocate from their own identical heap of word-sized cells, so the comparison is honest: the array reserves one contiguous block up front, while the linked list mallocs a scattered two-word node (data + next pointer) per element and leaves holes behind.

- Landing page: `/`
- Visualizer: `/visualizer`
- Interactive API docs: `/docs`

## Stack

- **Backend:** Python 3.12, FastAPI, Pydantic v2, Uvicorn
- **Frontend:** vanilla HTML, CSS and JavaScript served by the same process

The Python side owns all memory state. The browser posts actions and renders the snapshots it receives, including the animated pointer chase on a linked-list read.

## Run it

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cd backend && ../.venv/bin/uvicorn main:app --host 0.0.0.0 --port 3000
```

Then open http://localhost:3000/ for the landing page, or http://localhost:3000/visualizer for the simulation.

## What it demonstrates

- **Array:** contiguous reservation, base + index addressing, O(1) reads, zero per-element overhead, fixed capacity, O(n) inserts, reserved waste, refused overflow.
- **Linked list:** grow-on-demand allocation, two words per node, O(1) splice with a neighbour pointer, no reserved block, O(n) traversal reads, pointer-word overhead, external fragmentation when free words exist but no contiguous pair survives.
- **Head-to-head race:** reading the same index on both sides highlights the single address hop versus the dependent pointer load.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Backend status and live session count |
| `POST` | `/api/sessions` | Create a simulation with `heap_slots`, `array_capacity`, `warm_start`, `seed` |
| `GET` | `/api/sessions/{sid}` | Snapshot of both allocators |
| `POST` | `/api/sessions/{sid}/action` | `append`, `insert`, `remove`, `pop`, `clear` on one side |
| `POST` | `/api/sessions/{sid}/access` | Read one index and get the hop count |
| `POST` | `/api/sessions/{sid}/stress` | Run a randomised workload |

## Layout

```
backend/   simulation model and FastAPI app
frontend/  landing page, visualizer markup, styles, rendering logic
```

Operations that a real allocator would refuse — array overflow, out-of-range reads, running out of words, or having free words but no contiguous two-word pair — return HTTP 400 with an explanation instead of silently growing.
