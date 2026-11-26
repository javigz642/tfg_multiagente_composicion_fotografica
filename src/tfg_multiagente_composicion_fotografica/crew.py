from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from crewai.agents.agent_builder.base_agent import BaseAgent


@CrewBase
class TfgMultiagenteComposicionFotografica():
    """TfgMultiagenteComposicionFotografica crew"""

    agents: list[BaseAgent]
    tasks: list[Task]

    # Define aquí tus agentes (@agent) y tareas (@task), usando las claves
    # de config/agents.yaml y config/tasks.yaml.

    @crew
    def crew(self) -> Crew:
        """Creates the TfgMultiagenteComposicionFotografica crew"""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
