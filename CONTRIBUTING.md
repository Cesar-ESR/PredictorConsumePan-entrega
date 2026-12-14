# Cómo trabajamos

## Ramas

- `main` siempre funciona y es lo que se despliega (Amplify publica desde `main`). Nadie hace commits directos a `main`.
- Cada cambio va en una rama corta que sale de `main` y vuelve a `main` por Pull Request, idealmente el mismo día:

  | Prefijo | Para qué | Ejemplo |
  |---|---|---|
  | `feat/` | Funcionalidad nueva | `feat/lambda-newsvendor` |
  | `fix/` | Arreglo | `fix/factores-negativos` |
  | `docs/` | Solo documentación | `docs/diagrama-arquitectura` |
  | `chore/` | Configuración, dependencias | `chore/sam-template` |

- No usamos rama `dev`: con 2 personas y ramas que viven horas, solo agregaría un paso extra de merge sin proteger nada que el PR no proteja ya.

## Flujo

```powershell
git switch main
git pull
git switch -c feat/mi-cambio
# ...commits...
git fetch origin
git rebase origin/main          # ponerse al día antes del PR
git push -u origin feat/mi-cambio
gh pr create --fill
```

- El PR lo revisa la otra persona (aunque sea 5 minutos) y se integra con **Rebase and merge**: historia lineal, sin commits de merge. Si la rama tiene commits de "wip" o "arreglo", se usa **Squash and merge**.
- La rama se borra al integrarse.

## Commits

Formato [Conventional Commits](https://www.conventionalcommits.org/es/): `tipo(alcance): qué cambia`, en español y en imperativo.

- Tipos: `feat`, `fix`, `docs`, `chore`, `refactor`, `test`.
- Alcances: `ml`, `backend`, `frontend`, `contratos`, `infra`.
- Un commit = un cambio con sentido propio. Si rompe el contrato entre ML y backend, se marca con `!` (`feat(contratos)!: ...`) y se explica en el cuerpo con `BREAKING CHANGE:`.

## Acceso a AWS

- Cuenta del hackatón, región **us-east-2** (región base: fuera de ella los servicios se deniegan).
- Se entra con **AWS Builder ID** por invitación al proyecto. No hay usuarios IAM para personas ni llaves de acceso permanentes.
- Terminal: instalar el AWS CLI y ejecutar

  ```powershell
  aws login --profile pan --region us-east-2
  ```

  En el navegador se elige el proyecto. Si la terminal pregunta la región, escribir `us-east-2` completo.
- Si pregunta *"Configure AWS skills and the AWS MCP server for your AI coding agent(s)?"* → responder **`n`**. Ese asistente escribe reglas descargadas de internet en `CLAUDE.md`/`AGENTS.md` del proyecto.
- Las credenciales duran 12 h; al caducar se repite `aws login`.

## Reglas que no se rompen

- Nada de llaves, `.env` ni credenciales en el repo: es público. Las Lambdas usan roles de IAM.
- Nada de IDs de cuenta, correos ni configuración personal de agentes de IA (`AGENTS.md`, `.cursor/`, `.kiro/`, `.claude/settings.local.json`): `.gitignore` los excluye.
- Nada de datos crudos en el repo: viven en `data/` (ignorado por git).
- Cambios en `contracts/` se avisan a la otra persona antes de integrarse.
