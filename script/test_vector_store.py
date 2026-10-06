"""
Phase 7: automated tests for the persistent vector store — cold indexing,
warm cache (zero re-embedding), and incremental invalidation (editing one
chunk only re-embeds that chunk).
"""

import os

from dotenv import load_dotenv
from google import genai

from chunk_code import extract_chunks
from vector_store import delete_collection, get_collection, index_chunks

TEST_REPO_NAME = "test_fixtures"
FIXTURE_PATH = "script/fixtures/invalidation_test.py"


def read_fixture() -> str:
    with open(FIXTURE_PATH) as f:
        return f.read()


def write_fixture(source: str) -> None:
    with open(FIXTURE_PATH, "w") as f:
        f.write(source)


if __name__ == "__main__":
    load_dotenv()
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    # start clean so this test is repeatable — only this test's own
    # collection, not every repo's cached embeddings
    delete_collection(TEST_REPO_NAME)
    collection = get_collection(TEST_REPO_NAME)

    original_source = read_fixture()
    original_chunks = extract_chunks(original_source)

    # 1. cold run: everything should be embedded
    embedded, cached = index_chunks(collection, original_chunks, client, FIXTURE_PATH)
    cold_ok = embedded == len(original_chunks) and cached == 0
    print(f"[{'PASS' if cold_ok else 'FAIL'}] cold run: embedded={embedded}, cached={cached}")

    # 2. warm run: nothing changed, should be zero API calls
    embedded, cached = index_chunks(collection, original_chunks, client, FIXTURE_PATH)
    warm_ok = embedded == 0 and cached == len(original_chunks)
    print(f"[{'PASS' if warm_ok else 'FAIL'}] warm run: embedded={embedded}, cached={cached}")

    # 3. invalidation: edit one function only, expect exactly one re-embed
    modified_source = original_source.replace(
        "def subtract(a: int, b: int) -> int:\n    return a - b",
        "def subtract(a: int, b: int) -> int:\n    result = a - b\n    return result",
    )
    assert modified_source != original_source, "fixture content didn't change as expected"

    write_fixture(modified_source)
    modified_chunks = extract_chunks(modified_source)
    embedded, cached = index_chunks(collection, modified_chunks, client, FIXTURE_PATH)
    invalidation_ok = embedded == 1 and cached == len(modified_chunks) - 1
    print(f"[{'PASS' if invalidation_ok else 'FAIL'}] invalidation: embedded={embedded}, cached={cached}")

    # restore the fixture to its original state so the test is repeatable
    write_fixture(original_source)

    all_passed = cold_ok and warm_ok and invalidation_ok
    print(f"\n{'ALL PASSED' if all_passed else 'SOME FAILED'}")
