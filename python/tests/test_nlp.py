"""代码NLP模块单元测试 — 无需LLM API Key即可运行。"""

from src.nlp.code_nlp import (
    classify_code_unit,
    extract_entities,
    code_similarity,
    find_similar_units,
    clean_code_text,
    split_code_blocks,
)


class TestCodeClassification:
    def test_function_classification(self):
        category, confidence = classify_code_unit("def process_input(user_input):\n    return user_input")
        assert category == "function"
        assert confidence > 0

    def test_class_classification(self):
        category, _ = classify_code_unit("class UserService:\n    pass")
        assert category == "class"

    def test_import_classification(self):
        category, _ = classify_code_unit("import os\nimport sys")
        assert category == "import"

    def test_security_classification(self):
        category, _ = classify_code_unit("password = 'secret123'")
        assert category == "security"

    def test_unknown_classification(self):
        category, _ = classify_code_unit("# this is a comment")
        assert category in ["other", "function"]


class TestEntityExtraction:
    def test_extract_function_name(self):
        entities = extract_entities("def process_user_input(user_input):")
        types = [e.label for e in entities]
        assert "function_name" in types

    def test_extract_class_name(self):
        entities = extract_entities("class MyClass:")
        types = [e.label for e in entities]
        assert "class_name" in types

    def test_extract_api_key(self):
        entities = extract_entities("api_key = 'sk-live-abc123def456'")
        types = [e.label for e in entities]
        assert "api_key" in types

    def test_extract_url(self):
        entities = extract_entities("url = 'https://api.example.com'")
        types = [e.label for e in entities]
        assert "url" in types


class TestCodeSimilarity:
    def test_identical_texts(self):
        assert code_similarity("def hello():\n    pass", "def hello():\n    pass") == 1.0

    def test_different_texts(self):
        score = code_similarity("def hello():", "print('hello')")
        assert score < 0.5

    def test_similar_texts(self):
        score = code_similarity(
            "def process_input(user_input):\n    return user_input",
            "def process_input(input_data):\n    return input_data",
        )
        assert score > 0.7

    def test_empty_text(self):
        assert code_similarity("", "any code") == 0.0


class TestFindSimilarUnits:
    def test_find_similar(self):
        target = "def calculate_sum(a, b):\n    return a + b"
        candidates = [
            "def calculate_sum(x, y):\n    return x + y",
            "print('hello')",
            "def compute_sum(a, b):\n    return a + b",
        ]
        results = find_similar_units(target, candidates, threshold=0.5)
        assert len(results) > 0


class TestTextPreprocessing:
    def test_clean_text(self):
        result = clean_code_text("  def hello():   \n    pass  ")
        lines = result.splitlines()
        assert lines[0] == "def hello():"
        assert lines[1] == "    pass"

    def test_split_code_blocks(self):
        blocks = split_code_blocks("def a():\n    pass\n\nclass B:\n    pass")
        assert len(blocks) == 2