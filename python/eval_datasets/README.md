# Evaluation Datasets

This directory contains evaluation datasets and scripts for the Multi-Agent Contract Review System.

## Scripts

### `compute_ground_truth.py`
Computes ground truth for evaluation by analyzing sample contracts and code.

### `eval_structure.py`
Evaluates the structural analysis capabilities of the system.

### `eval_vulnerability.py`
Evaluates vulnerability detection in code and contracts.

### `vulnerability_testset.py`
Contains test cases for vulnerability detection.

## Usage

To run evaluations:

```bash
cd python
python eval_datasets/eval_structure.py
python eval_datasets/eval_vulnerability.py
```

## Dataset Structure

The evaluation system uses:
1. **Sample contracts** from `../sample-contracts/`
2. **Sample code** from `../sample-code/`
3. **Generated test cases** from the scripts in this directory

## Adding New Evaluations

1. Create a new evaluation script in this directory
2. Follow the existing pattern for output formatting
3. Update this README with usage instructions
4. Consider adding the script to CI/CD pipelines

## Output

Evaluation results are typically printed to stdout and may be saved to files in the parent directory or `../outputs/` if created.

## Notes

- These evaluations are for development and testing purposes
- For production evaluation, consider using larger, more diverse datasets
- Keep evaluation datasets separate from training data