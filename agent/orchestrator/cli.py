"""
CLI for agent orchestrator
"""

import asyncio
import logging
import sys
from typing import Optional

import click
from rich.console import Console
from rich.logging import RichHandler

from agent.orchestrator import AgentOrchestrator
from agent.orchestrator.models import AgentTask, OrchestratorConfig

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True)],
)

logger = logging.getLogger(__name__)
console = Console()


@click.group()
def cli():
    """Agent Scaffolding Orchestrator CLI"""
    pass


@cli.command()
@click.option("--workers", default=3, help="Number of worker nodes")
@click.option("--workspace", default="/tmp/agent-workspace", help="Workspace directory")
def start(workers: int, workspace: str):
    """Start the agent orchestrator"""

    console.print(f"[bold green]Starting Agent Orchestrator[/bold green]")
    console.print(f"Workers: {workers}")
    console.print(f"Workspace: {workspace}")

    config = OrchestratorConfig(
        num_workers=workers, workspace_base_dir=workspace
    )

    orchestrator = AgentOrchestrator(config)

    async def run():
        await orchestrator.initialize()
        await orchestrator.start()

        console.print("[bold green]Orchestrator started successfully![/bold green]")
        console.print("Press Ctrl+C to stop...")

        try:
            # Keep running
            while True:
                await asyncio.sleep(1)

                # Print status periodically
                status = orchestrator.get_status()
                console.print(f"\rStatus: {status['pending_tasks']} pending | "
                            f"{status['completed_tasks']} completed | "
                            f"{status['failed_tasks']} failed", end="")

        except KeyboardInterrupt:
            console.print("\n[yellow]Shutting down...[/yellow]")
            await orchestrator.shutdown()
            console.print("[bold green]Orchestrator stopped[/bold green]")

    try:
        asyncio.run(run())
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}")
        sys.exit(1)


@cli.command()
@click.option("--type", "task_type", required=True, help="Task type (terraform, verify, analyze)")
@click.option("--description", required=True, help="Task description")
@click.option("--environment", default="dev", help="Environment")
@click.option("--budget", type=int, default=50, help="Budget limit in USD")
def submit(task_type: str, description: str, environment: str, budget: int):
    """Submit a task to the orchestrator"""

    console.print(f"[bold]Submitting task:[/bold] {description}")

    # This is a placeholder - in a real implementation,
    # this would connect to a running orchestrator instance
    # via API or message queue

    task = AgentTask(
        id=f"task-{int(asyncio.get_event_loop().time())}",
        type=task_type,
        description=description,
        context={
            "environment": environment,
            "budget_limit": budget,
        },
    )

    console.print("[yellow]Note: This is a placeholder.[/yellow]")
    console.print("In production, this would submit to a running orchestrator via API.")
    console.print(f"\nTask details:")
    console.print(task.to_dict())


@cli.command()
def status():
    """Get orchestrator status"""

    console.print("[yellow]This would connect to running orchestrator for status[/yellow]")
    console.print("Feature coming soon!")


def main():
    """Main entry point"""
    cli()


if __name__ == "__main__":
    main()
