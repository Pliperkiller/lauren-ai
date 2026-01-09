# LAUREN AI - Developer Guide

Guia para entender y modificar el proyecto, orientada a ingenieros de datos con conocimientos basicos de desarrollo.

---

## Arquitectura General

```
Usuario (CLI)
    │
    ▼
┌─────────────────────────────────────────────┐
│  CLI Layer (src/cli/main.py)                │
│  - Typer commands: chat, edit, search       │
│  - Parsea argumentos                        │
│  - Invoca al orquestador                    │
└─────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────┐
│  Orchestrator (src/agent/orchestrator.py)   │
│  - Coordina flujo de conversacion           │
│  - Maneja tool calls                        │
│  - Usa patron ReAct                         │
└─────────────────────────────────────────────┘
    │
    ├──────────────────┬──────────────────┐
    ▼                  ▼                  ▼
┌──────────┐    ┌──────────┐    ┌──────────┐
│   LLM    │    │  Tools   │    │  Memory  │
│ (Ollama) │    │ (21 total)│   │ (SQLite) │
└──────────┘    └──────────┘    └──────────┘
```

---

## Flujo de una Solicitud

1. **Usuario escribe**: `ai-agent chat "Create RSI strategy"`
2. **CLI** parsea y llama a `orchestrator.process_message()`
3. **Orchestrator** envia mensaje al LLM con lista de tools disponibles
4. **LLM** decide que tool usar (ej: `tradloop_strategy_generator`)
5. **Orchestrator** ejecuta el tool con los parametros del LLM
6. **Tool** retorna resultado
7. **Orchestrator** envia resultado al LLM para generar respuesta final
8. **Respuesta** se muestra al usuario

---

## Archivos Clave

### Entry Points

| Archivo | Proposito |
|---------|-----------|
| `src/cli/main.py` | Comandos CLI (chat, edit, search) |
| `src/agent/orchestrator.py` | Cerebro del agente, coordina todo |

### LLM Integration

| Archivo | Proposito |
|---------|-----------|
| `src/llm/ollama_client.py` | Cliente HTTP async para Ollama |
| `src/llm/prompts.py` | Templates de prompts del sistema |

### Tools

| Archivo | Proposito |
|---------|-----------|
| `src/tools/base.py` | Clase base `BaseTool` |
| `src/tools/registry.py` | Registro y permisos de tools |
| `src/tools/file_ops.py` | 11 tools de archivos |
| `src/tools/memory_tools.py` | 3 tools de memoria |
| `src/tools/tradloop_tools/*.py` | 6 tools de trading |

### Database

| Archivo | Proposito |
|---------|-----------|
| `src/memory/models.py` | Modelos SQLAlchemy (8 tablas) |
| `src/memory/database.py` | Operaciones CRUD (32 metodos) |

---

## Como Agregar un Nuevo Tool

### Paso 1: Crear la clase del tool

Crea archivo en `src/tools/` o modifica uno existente:

```python
# src/tools/my_tools.py
from src.tools.base import BaseTool, ToolParameter, ToolResult

class MyNewTool(BaseTool):
    """Descripcion del tool para el LLM."""

    name = "my_new_tool"
    description = "What this tool does - the LLM reads this"

    parameters = [
        ToolParameter(
            name="input_data",
            type="string",
            description="Description for the LLM",
            required=True
        ),
        ToolParameter(
            name="option",
            type="string",
            description="Optional parameter",
            required=False,
            default="default_value"
        )
    ]

    async def execute(self, **kwargs) -> ToolResult:
        input_data = kwargs.get("input_data")
        option = kwargs.get("option", "default_value")

        try:
            # Tu logica aqui
            result = f"Processed: {input_data}"

            return ToolResult(
                success=True,
                data={"result": result},
                message=f"Successfully processed"
            )
        except Exception as e:
            return ToolResult(
                success=False,
                error=str(e),
                message=f"Failed: {e}"
            )
```

### Paso 2: Registrar el tool

En `src/tools/registry.py`, agrega el import y registro:

```python
from src.tools.my_tools import MyNewTool

# En la funcion get_default_tools():
def get_default_tools() -> List[BaseTool]:
    return [
        # ... tools existentes ...
        MyNewTool(),
    ]
```

### Paso 3: Reinstalar

```bash
cd ~/code/ai-agent
pip install -e . --force-reinstall --no-deps
```

### Paso 4: Probar

```bash
ai-agent chat "Use my_new_tool with input_data='test'" --verbose
```

---

## Como Modificar el Comportamiento del LLM

### Cambiar el System Prompt

Edita `src/llm/prompts.py`:

```python
SYSTEM_PROMPT = """
You are LAUREN AI, a helpful assistant...

# Agrega instrucciones aqui
When the user asks about X, always do Y.
"""
```

### Agregar Contexto Especifico

En el orchestrator (`src/agent/orchestrator.py`), modifica `_build_messages()`:

```python
def _build_messages(self, user_message: str) -> List[dict]:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        # Agrega contexto adicional aqui
        {"role": "system", "content": "Additional context..."},
    ]
    # ...
```

---

## Como Agregar una Tabla a la Base de Datos

### Paso 1: Definir el modelo

En `src/memory/models.py`:

```python
from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()

class MyNewTable(Base):
    __tablename__ = "my_new_table"

    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)
    data = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Foreign key (opcional)
    project_id = Column(Integer, ForeignKey("projects.id"))
```

### Paso 2: Agregar operaciones CRUD

En `src/memory/database.py`:

```python
class Database:
    # ... metodos existentes ...

    def create_my_record(self, name: str, data: str) -> int:
        """Crea un nuevo registro."""
        with self.session() as session:
            record = MyNewTable(name=name, data=data)
            session.add(record)
            session.commit()
            return record.id

    def get_my_records(self, limit: int = 10) -> List[MyNewTable]:
        """Obtiene registros."""
        with self.session() as session:
            return session.query(MyNewTable)\
                .order_by(MyNewTable.created_at.desc())\
                .limit(limit)\
                .all()
```

### Paso 3: Crear migracion (opcional)

En `migrations/XXX_add_my_table.sql`:

```sql
CREATE TABLE IF NOT EXISTS my_new_table (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(255) NOT NULL,
    data TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    project_id INTEGER REFERENCES projects(id)
);
```

---

## Como Agregar un Nuevo Indicador Tecnico

Edita `src/tools/tradloop_tools/indicator_tool.py`:

```python
SUPPORTED_INDICATORS = {
    # ... indicadores existentes ...
    "my_indicator": {
        "name": "My Custom Indicator",
        "params": ["period"],
        "defaults": {"period": 14}
    }
}

async def _calculate_indicator(self, data, indicator, params):
    if indicator == "my_indicator":
        period = params.get("period", 14)
        # Logica del indicador
        result = data['close'].rolling(window=period).mean()
        return {"my_indicator": result.tolist()}
```

---

## Estructura de Datos

### Trading Strategy (tabla: trading_strategies)

```python
{
    "id": 1,
    "name": "RSI Mean Reversion",
    "class_name": "RSIMeanReversionStrategy",
    "code": "class RSIMeanReversionStrategy...",
    "indicators_used": ["RSI"],
    "validation_status": "valid",
    "created_at": "2026-01-07T10:00:00"
}
```

### Backtest Result (tabla: backtests)

```python
{
    "id": 1,
    "strategy_id": 1,
    "symbol": "BTC/USDT",
    "exchange": "binance",
    "timeframe": "1h",
    "sharpe_ratio": 1.45,
    "total_return_pct": 23.5,
    "max_drawdown_pct": -12.3,
    "total_trades": 45,
    "win_rate": 0.62,
    "detailed_metrics": {...},  # JSON
    "trades": [...],            # JSON
    "equity_curve": [...]       # JSON
}
```

### Decision (tabla: decisions)

```python
{
    "id": 1,
    "project_id": 1,
    "decision_text": "Using PostgreSQL for database",
    "category": "architecture",
    "tags": ["database", "backend"],
    "reasoning": "User preference",
    "created_at": "2026-01-07T10:00:00"
}
```

---

## Debugging

### Ver logs en tiempo real

```bash
tail -f ~/.ai-agent/logs/agent.log
```

### Habilitar modo verbose

```bash
ai-agent chat "test" --verbose
```

### Inspeccionar base de datos

```bash
sqlite3 ~/.ai-agent/memory.db

# Ver tablas
.tables

# Ver esquema
.schema trading_strategies

# Consultar datos
SELECT name, validation_status FROM trading_strategies;
SELECT sharpe_ratio, total_return_pct FROM backtests ORDER BY sharpe_ratio DESC LIMIT 5;
```

### Testear un tool aislado

```python
# test_tool.py
import asyncio
from src.tools.my_tools import MyNewTool

async def test():
    tool = MyNewTool()
    result = await tool.execute(input_data="test")
    print(result)

asyncio.run(test())
```

---

## Patrones de Codigo Comunes

### Async/Await

Todo el proyecto usa async:

```python
async def my_function():
    result = await some_async_operation()
    return result
```

### Tool Result Pattern

Los tools siempre retornan `ToolResult`:

```python
# Exito
return ToolResult(success=True, data={"key": "value"}, message="Done")

# Error
return ToolResult(success=False, error="Error message")
```

### Database Context Manager

```python
with self.session() as session:
    # Operaciones de DB aqui
    session.add(record)
    session.commit()
# Session se cierra automaticamente
```

---

## Configuracion de Modelos

### Cambiar modelo por defecto

Edita `.env`:

```bash
DEFAULT_MODEL=deepseek-coder:33b
CODE_MODEL=deepseek-coder:33b
STRATEGY_MODEL=deepseek-coder:33b
FAST_MODEL=llama3:8b
```

### Usar modelo especifico por tarea

En `src/agent/orchestrator.py`, busca donde se selecciona el modelo:

```python
def _get_model_for_task(self, task_type: str) -> str:
    models = {
        "code": os.getenv("CODE_MODEL", "deepseek-coder:33b"),
        "strategy": os.getenv("STRATEGY_MODEL", "deepseek-coder:33b"),
        "fast": os.getenv("FAST_MODEL", "llama3:8b"),
    }
    return models.get(task_type, os.getenv("DEFAULT_MODEL"))
```

---

## Testing

### Test manual rapido

```bash
# Verificar que funciona
ai-agent doctor

# Test basico
ai-agent chat "Hello"

# Test de tool
ai-agent chat "List files in src/" --verbose
```

### Test de trading

```bash
# Data
ai-agent chat "Fetch BTC/USDT from Binance, 3 days, 1h"

# Strategy
ai-agent chat "Create simple RSI strategy"

# Backtest
ai-agent chat "Backtest the strategy"
```

---

## Errores Comunes y Soluciones

### "Model not found"

```bash
ollama list                    # Ver modelos instalados
ollama pull llama3:8b          # Instalar modelo
```

### "Tool not registered"

```bash
cd ~/code/ai-agent
pip install -e . --force-reinstall --no-deps
```

### "Database locked"

```bash
# Solo un proceso puede escribir a la vez
# Cierra otras instancias de ai-agent
```

### "ImportError"

```bash
# Verificar dependencias
pip install -e .

# O reinstalar
pip install -e . --force-reinstall
```

---

## Flujo de Desarrollo Recomendado

1. **Crear rama**: `git checkout -b feature/my-feature`
2. **Hacer cambios**: Editar archivos
3. **Reinstalar**: `pip install -e . --force-reinstall --no-deps`
4. **Probar**: `ai-agent chat "test" --verbose`
5. **Ver logs**: `tail -f ~/.ai-agent/logs/agent.log`
6. **Iterar**: Repetir 2-5 hasta que funcione
7. **Commit**: `git add . && git commit -m "feat: description"`

---

## Recursos Adicionales

- **SQLAlchemy docs**: https://docs.sqlalchemy.org/
- **Typer docs**: https://typer.tiangolo.com/
- **Ollama API**: https://github.com/ollama/ollama/blob/main/docs/api.md
- **CCXT docs**: https://docs.ccxt.com/
