# Automatic Solution Generator (ASG)

A Python-based tool that automates solution generation by interacting with the OpenCode API to create, manage, and monitor AI agent sessions for solving development tasks.

## Overview

The Automatic Solution Generator provides an automated workflow to:
- Connect to OpenCode API instances
- Manage AI agent sessions
- Execute prompts and commands programmatically
- Monitor session progress and retrieve results
- Generate solutions iteratively for project requirements

## Prerequisites

- **Python** >= 3.14
- **OpenCode server** running and accessible via API

## Installation

1. **Clone or navigate to the project directory:**

   ```bash
   cd automatic-solution-generator
   ```

2. **Create and activate a virtual environment:**

   ```bash
   uv venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

3. **Install dependencies:**

   ```bash
   uv sync
   ```

   Or install directly with pip:

   ```bash
   pip install pyyaml requests curlify waiting
   ```

## Configuration

The ASG requires a YAML configuration file to run. Create a configuration file with the following parameters:

```yaml
# config.yaml example
project_path: "/path/to/project/directory"
project_requirements: "/path/to/requirements.txt"
opencode_base_url: "http://localhost:8000"
opencode_user: "your_username"
opencode_password: "your_password"
model: "provider/model-name"
```

### Configuration Parameters

| Parameter | Type | Description |
|-----------|------|-------------|
| `project_path` | string | Absolute path where generated solutions will be created |
| `project_requirements` | string | Path to a file containing project requirements or prompts |
| `opencode_base_url` | string | Base URL of the OpenCode API server |
| `opencode_user` | string | Username for OpenCode API authentication |
| `opencode_password` | string | Password for OpenCode API authentication |
| `model` | string | Model specification in format `providerID/modelID` (e.g., `opencode/big-pickle`) |
| `tasks_per_sprint` | int | Maximum open tickets per sprint (default `5`) |
| `max_stalled_sprints` | int | Consecutive sprints without progress before aborting (default `3`) |
| `generation_follow_ups` | int | Follow-up prompts when the PRD or tickets are missing after a session (default `2`) |
| `session_timeout` | number | Seconds to wait for an agent session; on expiry it is interrupted and the ticket phase is retried next sprint (default `1800`) |
| `repository` | string | Optional Git remote of the generated project (e.g., `git@github.com:user/app.git`). The project is initialized as a repository with this `origin`, agents follow the `trunk-based-development` skill, and each ticket works on a short-lived branch `ticket/<ID>` that the orchestrator pushes after each completed phase and rebases and fast-forwards into the trunk only when the ticket is `done` (the branch is then deleted) |
| `repository_branch` | string | Trunk branch used with `repository`. When omitted, the default branch of the remote is used if it exists, otherwise `main` |
| `max_integration_attempts` | int | Attempts to integrate a finished ticket branch into the trunk (default `2`). On a conflict the trunk is merged into the branch and the implementing agent resolves it. Branches of closed tickets left unmerged by an earlier run are integrated when the generator starts and finishes |
| `resume` | bool | Reuse an existing PRD and tickets and continue from the latest sprint (default `true`); set `false` or delete the project directory to start over. There is no need to regenerate a project when the interview or the generator changes: see `audit_existing_repository` |
| `audit_existing_repository` | bool | Audit an already built project instead of rebuilding it (default `true`). When the customer interview changed, or the generator's agents and skills (`.opencode/agents`, `.opencode/skills`) changed since the last run (or were never recorded), the `project-manager` compares the existing repository with the PRD and the delivery contract and creates `backlog` tickets only for what is missing; the sprints then implement them and the delivery verification and UAT run on the result. The fingerprints are kept in `.prd-interview.sha256` and `.generator-contract.sha256` in the project directory and are recorded only after the audit succeeded |
| `verify_delivery` | bool | Verify the finished product before the run ends (default `true`). The trunk is cloned from `repository` into an empty directory and `docker build -t <image> .` and `docker compose -f docker-compose.test.yml run --rm tests` are run there. The product must also be runnable: `docker-compose.yml` must start it (`docker compose up --build --detach --wait`) and define a `smoke` service (`docker compose run --rm smoke`) that QA uses as a smoke test of the main features. `README.md` must document all of these commands. Requires `repository`; set `false` to skip it explicitly |
| `delivery_checks` | list | Shell commands run in the clean clone instead of the detected Docker checks (for example `["make verify"]`) |
| `delivery_check_timeout` | number | Seconds allowed for each delivery check (default `1800`) |
| `max_delivery_fix_rounds` | int | Rounds of fixing after a failed verification (default `2`). Each failed check becomes a `P0` `DEFECT-NNN` ticket, the sprints run again and the product is re-verified; the run fails if it still does not pass |
| `run_uat` | bool | Run the user acceptance test after the delivery verification (default: the value of `verify_delivery`). The `product-manager` starts the product with `docker compose up`, checks every PRD requirement against it and writes `uat-report.json`; each rejected requirement becomes a `P0` `DEFECT-NNN` ticket, the sprints run again, the product is re-verified and accepted again |
| `max_uat_fix_rounds` | int | Rounds of fixing after a rejected UAT (default `2`); the run fails if the product is still not accepted |
| `create_release` | bool | Release the product once it has passed the delivery verification and the UAT (default `true`; requires `repository`). The tip of the remote trunk, the exact commit that was verified, gets an annotated tag `vX.Y.Z` whose message lists the commit subjects since the previous release, and the tag is pushed. The first release is `v1.0.0` and later ones bump the minor number; a trunk tip that is already tagged is not released twice. When the remote is hosted on GitHub and the GitHub CLI `gh` is installed and authenticated, a GitHub release with the same notes is also published. A failure while releasing is logged and never aborts the run |
| `release_version` | string | Version of the release as `X.Y.Z` (for example `0.1.0`) instead of the automatic one |

## Usage

### Running the Main Generator

Execute the main script with a configuration file:

```bash
python main.py --config config.yaml
```

Or using the short form:

```bash
python main.py -c config.yaml
```

### Using the Opencode Example Script

A standalone example script is provided for testing the API directly:

```bash
python scripts/opencode-example.py
```

You can customize it using environment variables:

```bash
export OPENCODE_BASE_URL="http://localhost:8000"
export OPENCODE_USERNAME="user"
export OPENCODE_PASSWORD="password"
export OPENCODE_AGENT="build"
export OPENCODE_MODEL="opencode/big-pickle"
export OPENCODE_MESSAGE="Create a Python script that prints Hello World"
python scripts/opencode-example.py
```

## Project Structure

```
automatic-solution-generator/
├── main.py                 # Main entry point
├── src/
│   └── asg.py             # AutomaticSolutionGenerator class
├── utils/
│   ├── config_utils.py    # Configuration file handling
│   ├── log_utils.py       # Logging utilities
│   └── opencode_api.py    # OpenCode API client
├── scripts/
│   └── opencode-example.py # Example API usage script
├── tests/
│   └── test_opencode_api.py # Unit tests
├── logs/                   # Log files directory (auto-created)
├── build/                  # Build output directory
└── pyproject.toml         # Project dependencies and metadata
```

## Module Reference

### `OpencodeAPI` Class

The main API client with the following methods:

| Method | Description |
|--------|-------------|
| `get_health()` | Check if OpenCode server is running |
| `get_info()` | Retrieve server information |
| `get_config()` | Get current OpenCode configuration |
| `get_openapi()` | Fetch OpenAPI specification |
| `get_agents()` | List available agents |
| `get_session(agent, model, directory)` | Create a new session |
| `send_prompt(session, message, files)` | Send a prompt to a session |
| `get_session_messages(session)` | Retrieve session messages |
| `wait_session_messages(session, timeout)` | Wait for session completion |
| `execute_command(session, command_name, text, ...)` | Execute commands in a session |

### `AutomaticSolutionGenerator` Class

Main orchestrator class that:
- Validates OpenCode connection
- Loads project requirements
- Manages sprint cycles
- Coordinates agent interactions

### `LogUtils` Class

Provides logging functionality:
- Console and file logging
- Timestamp-based log file naming
- JSON dictionary export capability

## Logging

Logs are automatically saved to the `logs/` directory with the following format:

- Daily log files: `logs/YYYYMMDD-asg.log`
- JSON exports: `logs/YYYYMMDDHHMMSS-{resource}.json`

## Requirements File Format

The `project_requirements` file should contain:
- Clear description of the desired solution
- Any specific constraints or guidelines
- Example inputs and expected outputs

Example:
```
Create a Python script called hello_world.py that:
1. Prints "Hello, World!" to the console
2. Uses proper Python conventions
3. Is placed in the build directory
```

## Troubleshooting

### Connection Issues

- Verify OpenCode server is running: `curl http://localhost:8000/api/info`
- Check authentication credentials
- Ensure the base URL is correct

### Permission Errors

- Verify file write permissions in `project_path`
- Check virtual environment activation

### Model Errors

- Confirm the model ID exists in your OpenCode instance
- Verify provider format: `providerID/modelID`

## License

This project is licensed under the terms specified in the LICENSE file.

## Development

To run tests:

```bash
python -m pytest tests/
```

## Contributing

Contributions are welcome! Please feel free to submit issues and pull requests.
