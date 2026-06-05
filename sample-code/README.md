# Sample Code

This directory contains sample code files used for evaluation and demonstration of the Multi-Agent Contract Review System.

## Files

### `clean_module.py`
A well-structured Python module that follows best practices. Used as a positive example for code review.

### `vulnerable_app.py`
A Python application with various security vulnerabilities and code quality issues. Used for testing the system's ability to detect:
- SQL injection vulnerabilities
- Hardcoded credentials
- Missing input validation
- Poor error handling
- Code style violations

## Usage

These sample files are used by:
1. **Evaluation scripts** in `python/eval_datasets/`
2. **Demonstration purposes** to show the system's capabilities
3. **Testing** the code review functionality

## Adding New Sample Code

1. Add new sample files to this directory
2. Document the purpose and key features of each file
3. Update this README with descriptions
4. Consider adding corresponding test cases to the evaluation scripts

## Notes

- These are synthetic examples created for testing
- Real-world code may have different patterns and issues
- Use these samples as a starting point for understanding the system's capabilities