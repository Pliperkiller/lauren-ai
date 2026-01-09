"""Allow running the package as a module: python -m ai_agent"""

from .cli.main import app

if __name__ == "__main__":
    app()
