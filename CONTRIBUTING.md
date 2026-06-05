# Contributing to Multi-Agent Code Review System

Thank you for your interest in contributing to the Multi-Agent Code Review System! This document provides guidelines and instructions for contributing.

## Code of Conduct

Please read and follow our [Code of Conduct](CODE_OF_CONDUCT.md).

## How to Contribute

### Reporting Bugs
- Use the GitHub Issues tracker
- Include a clear description, steps to reproduce, and expected vs actual behavior
- Include version information (Python/Java/Go versions, package versions)

### Suggesting Features
- Open an issue with the "enhancement" label
- Describe the feature and its use case
- If possible, provide a mockup or example

### Pull Requests
1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## Development Setup

### Prerequisites
- Python 3.11+ (for Python implementation)
- Java 17+ (for Java implementation)
- Go 1.21+ (for Go implementation)
- Node.js 18+ (for frontend)
- Docker (optional, for containerized deployment)

### Installation

#### Python Version
```bash
cd python
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

#### Java Version
```bash
cd java
mvn clean install
```

#### Go Version
```bash
cd golang
go mod download
go build ./cmd
```

#### Frontend
```bash
cd frontend
npm install
```

### Running Tests

#### Python
```bash
cd python
pytest
```

#### Java
```bash
cd java
mvn test
```

#### Go
```bash
cd golang
go test ./...
```

## Code Style

### Python
- Follow [PEP 8](https://www.python.org/dev/peps/pep-0008/)
- Use type hints where appropriate
- Document public functions with docstrings (Google style)

### Java
- Follow Google Java Style Guide
- Use meaningful variable and method names
- Include Javadoc comments for public classes and methods

### Go
- Follow [Effective Go](https://golang.org/doc/effective_go)
- Use `gofmt` for formatting
- Include godoc comments for exported functions

### Commit Messages
- Use present tense ("Add feature" not "Added feature")
- Limit first line to 72 characters
- Reference issues and pull requests

## Project Structure
```
multi-agent-contract-review/
├── python/           # Python implementation
├── java/            # Java implementation
├── golang/          # Go implementation
├── frontend/        # Next.js frontend
├── docs/            # Documentation
├── sample-code/     # Sample code for evaluation
├── sample-contracts/# Sample contracts
└── .github/         # GitHub workflows
```

## Documentation
- Update README.md for user-facing changes
- Add docstrings/Javadoc/godoc for new functions/classes
- Update API documentation if needed
- Keep the tutorial documents in `docs/` up to date

## Multi-Language Contributions
This project supports three implementations (Python, Java, Go). When contributing:
1. If adding a feature, consider implementing it in all three languages
2. If fixing a bug, check if it affects other implementations
3. Keep the APIs consistent across implementations

## Questions?
Feel free to open an issue or contact the maintainers.