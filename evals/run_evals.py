"""Runnable ADK evaluation harness with explicit pass thresholds."""

from __future__ import annotations

import asyncio
from pathlib import Path

from google.adk.evaluation.agent_evaluator import AgentEvaluator


async def main() -> None:
    eval_dir = Path(__file__).parent
    await AgentEvaluator.evaluate(
        agent_module="travel_concierge",
        eval_dataset_file_path_or_dir=str(eval_dir / "travel_concierge.evalset.json"),
        num_runs=1,
    )


if __name__ == "__main__":
    asyncio.run(main())
