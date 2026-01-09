-- Migración para agregar tabla user_profile
-- Ejecutar con: python -m src.memory.migrate

CREATE TABLE IF NOT EXISTS user_profile (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER UNIQUE NOT NULL,

    -- DATOS PERSONALES
    nombres VARCHAR(100),
    apellidos VARCHAR(100),
    fecha_nacimiento DATE,
    nacionalidad VARCHAR(50),
    direccion VARCHAR(255),
    codigo_postal VARCHAR(20),
    profesion VARCHAR(100),
    telefono VARCHAR(30),
    email VARCHAR(100),
    idiomas JSON,

    -- DATOS DE TRADING/FINANZAS
    perfil_riesgo VARCHAR(20) CHECK(perfil_riesgo IN ('conservador', 'moderado', 'agresivo')),
    estrategias_preferidas JSON,
    instrumentos JSON,
    capital_disponible DECIMAL(15, 2),
    broker VARCHAR(100),
    mercados_operados JSON,
    timeframes_favoritos JSON,
    indicadores_favoritos JSON,

    -- GENERIC DATA
    generic_data JSON,

    -- METADATA
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,

    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_user_profile_project ON user_profile(project_id);
CREATE INDEX IF NOT EXISTS idx_user_profile_email ON user_profile(email);
CREATE INDEX IF NOT EXISTS idx_user_profile_profesion ON user_profile(profesion);
