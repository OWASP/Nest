import json
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, call, patch

import openai

from apps.ai.common.utils import (
    create_chunks_and_embeddings,
    extract_json_from_markdown,
    regenerate_chunks_for_context,
)


class MockEmbeddingData:
    def __init__(self, embedding):
        self.embedding = embedding


class TestUtils:
    @patch("apps.ai.common.utils.Chunk.update_data")
    @patch("apps.ai.common.utils.time.sleep")
    @patch("apps.ai.common.utils.datetime")
    def test_create_chunks_and_embeddings_success(
        self, mock_datetime, mock_sleep, mock_update_data
    ):
        """Tests the successful path where the OpenAI API returns embeddings."""
        base_time = datetime.now(UTC)
        mock_datetime.now.return_value = base_time
        mock_datetime.UTC = UTC
        mock_datetime.timedelta = timedelta

        mock_openai_client = MagicMock()
        mock_api_response = MagicMock()
        mock_api_response.data = [
            MockEmbeddingData([0.1, 0.2]),
            MockEmbeddingData([0.3, 0.4]),
        ]
        mock_openai_client.embeddings.create.return_value = mock_api_response

        mock_chunk1 = MagicMock()
        mock_chunk2 = MagicMock()
        mock_update_data.side_effect = [mock_chunk1, mock_chunk2]

        all_chunk_texts = ["first chunk", "second chunk"]
        mock_content_object = MagicMock()

        result = create_chunks_and_embeddings(
            all_chunk_texts,
            mock_content_object,
            mock_openai_client,
        )

        mock_openai_client.embeddings.create.assert_called_once_with(
            input=all_chunk_texts,
            model="text-embedding-3-small",
        )

        mock_update_data.assert_has_calls(
            [
                call(
                    text="first chunk",
                    embedding=[0.1, 0.2],
                    context=mock_content_object,
                    save=True,
                ),
                call(
                    text="second chunk",
                    embedding=[0.3, 0.4],
                    context=mock_content_object,
                    save=True,
                ),
            ]
        )

        assert result == [mock_chunk1, mock_chunk2]

        mock_sleep.assert_not_called()

    @patch("apps.ai.common.utils.logger")
    def test_create_chunks_and_embeddings_api_error(self, mock_logger):
        """Tests the failure path where the OpenAI API raises an exception."""
        mock_openai_client = MagicMock()

        mock_openai_client.embeddings.create.side_effect = openai.OpenAIError(
            "API connection failed"
        )

        result = create_chunks_and_embeddings(
            chunk_texts=["some text"],
            context=MagicMock(),
            openai_client=mock_openai_client,
        )

        mock_logger.exception.assert_called_once_with("Failed to create chunks and embeddings")

        assert result == []

    @patch("apps.ai.common.utils.logger")
    @patch("apps.ai.common.utils.Chunk.update_data")
    def test_create_chunks_and_embeddings_none_context(self, mock_update_data, mock_logger):
        """Tests the failure path when context is None."""
        mock_openai_client = MagicMock()

        mock_response = MagicMock()
        mock_response.data = [MagicMock(embedding=[0.1, 0.2, 0.3])]
        mock_openai_client.embeddings.create.return_value = mock_response

        mock_update_data.side_effect = AttributeError("Context is required")

        result = create_chunks_and_embeddings(
            chunk_texts=["some text"],
            context=None,
            openai_client=mock_openai_client,
        )

        mock_logger.exception.assert_called_once_with("Failed to create chunks and embeddings")
        assert result == []

    @patch("apps.ai.common.utils.Chunk.update_data")
    @patch("apps.ai.common.utils.time.sleep")
    @patch("apps.ai.common.utils.datetime")
    def test_create_chunks_and_embeddings_sleep_called(
        self, mock_datetime, mock_sleep, mock_update_data
    ):
        """Tests that sleep is called when needed."""
        base_time = datetime.now(UTC)
        mock_datetime.now.return_value = base_time
        mock_datetime.UTC = UTC
        mock_datetime.timedelta = timedelta

        mock_openai_client = MagicMock()
        mock_api_response = MagicMock()
        mock_api_response.data = [MockEmbeddingData([0.1, 0.2])]
        mock_openai_client.embeddings.create.return_value = mock_api_response

        mock_chunk_instance = MagicMock()
        mock_update_data.return_value = mock_chunk_instance

        mock_content_object = MagicMock()

        result = create_chunks_and_embeddings(
            ["test chunk"],
            mock_content_object,
            mock_openai_client,
        )

        mock_sleep.assert_not_called()
        assert result == [mock_chunk_instance]

    @patch("apps.ai.common.utils.Chunk.update_data")
    @patch("apps.ai.common.utils.time.sleep")
    @patch("apps.ai.common.utils.datetime")
    def test_create_chunks_and_embeddings_no_sleep_with_current_settings(
        self, mock_datetime, mock_sleep, mock_update_data
    ):
        """Tests that sleep is not called with current offset settings."""
        base_time = datetime.now(UTC)
        mock_datetime.now.return_value = base_time
        mock_datetime.UTC = UTC
        mock_datetime.timedelta = timedelta

        mock_openai_client = MagicMock()
        mock_api_response = MagicMock()
        mock_api_response.data = [MockEmbeddingData([0.1, 0.2])]
        mock_openai_client.embeddings.create.return_value = mock_api_response

        mock_chunk_instance = MagicMock()
        mock_update_data.return_value = mock_chunk_instance
        mock_context_obj = MagicMock()

        result = create_chunks_and_embeddings(
            ["test chunk"],
            mock_context_obj,
            mock_openai_client,
        )

        mock_sleep.assert_not_called()
        mock_update_data.assert_called_once_with(
            text="test chunk", embedding=[0.1, 0.2], context=mock_context_obj, save=True
        )
        assert result == [mock_chunk_instance]

    @patch("apps.ai.common.utils.Chunk.update_data")
    @patch("apps.ai.common.utils.time.sleep")
    @patch("apps.ai.common.utils.datetime")
    def test_create_chunks_and_embeddings_sleep_when_rate_limited(
        self, mock_datetime, mock_sleep, mock_update_data
    ):
        """Tests that sleep is called when rate limiting is needed."""
        base_time = datetime.now(UTC)

        mock_datetime.now.side_effect = [
            base_time,
            base_time,
        ]
        mock_datetime.UTC = UTC
        mock_datetime.timedelta = timedelta

        mock_openai_client = MagicMock()
        mock_api_response = MagicMock()
        mock_api_response.data = [MockEmbeddingData([0.1, 0.2])]
        mock_openai_client.embeddings.create.return_value = mock_api_response

        mock_chunk_instance = MagicMock()
        mock_update_data.return_value = mock_chunk_instance

        with (
            patch("apps.ai.common.utils.DEFAULT_LAST_REQUEST_OFFSET_SECONDS", 5),
            patch("apps.ai.common.utils.MIN_REQUEST_INTERVAL_SECONDS", 10),
        ):
            mock_context_obj = MagicMock()

            result = create_chunks_and_embeddings(
                ["test chunk"],
                mock_context_obj,
                mock_openai_client,
            )

        mock_sleep.assert_called_once()
        assert result == [mock_chunk_instance]

    @patch("apps.ai.common.utils.Chunk.update_data")
    def test_create_chunks_and_embeddings_filter_none_chunks(self, mock_update_data):
        """Tests that None chunks are filtered out from results."""
        mock_openai_client = MagicMock()
        mock_api_response = MagicMock()
        mock_api_response.data = [
            MockEmbeddingData([0.1, 0.2]),
            MockEmbeddingData([0.3, 0.4]),
        ]
        mock_openai_client.embeddings.create.return_value = mock_api_response

        mock_chunk_instance = MagicMock()
        mock_update_data.side_effect = [mock_chunk_instance, None]

        mock_context_obj = MagicMock()

        result = create_chunks_and_embeddings(
            ["first chunk", "second chunk"],
            mock_context_obj,
            mock_openai_client,
        )

        assert len(result) == 1
        assert result[0] == mock_chunk_instance


class TestRegenerateChunksForContext:
    """Test cases for regenerate_chunks_for_context function."""

    @patch("apps.ai.common.utils.logger")
    @patch("apps.ai.common.utils.OpenAI")
    @patch("apps.ai.common.utils.create_chunks_and_embeddings")
    @patch("apps.ai.common.utils.Chunk.split_text")
    def test_regenerate_chunks_for_context_success(
        self, mock_split_text, mock_create_chunks, mock_openai_class, mock_logger
    ):
        """Test successful regeneration of chunks for context."""
        context = MagicMock()
        context.content = "This is test content for chunking"

        mock_existing_chunks = MagicMock()
        context.chunks = mock_existing_chunks

        new_chunk_texts = ["chunk1", "chunk2"]
        mock_split_text.return_value = new_chunk_texts

        mock_openai_client = MagicMock()
        mock_openai_class.return_value = mock_openai_client

        regenerate_chunks_for_context(context)

        mock_existing_chunks.all.assert_called_once()
        mock_existing_chunks.all().delete.assert_called_once()

        mock_split_text.assert_called_once_with(context.content)

        mock_openai_class.assert_called_once()

        mock_create_chunks.assert_called_once_with(
            chunk_texts=new_chunk_texts,
            context=context,
            openai_client=mock_openai_client,
            save=True,
        )

        mock_logger.info.assert_called_once_with(
            "Successfully completed chunk regeneration for new context"
        )

    @patch("apps.ai.common.utils.logger")
    @patch("apps.ai.common.utils.Chunk.split_text")
    def test_regenerate_chunks_for_context_no_content(self, mock_split_text, mock_logger):
        """Test regeneration when there's no content to chunk."""
        context = MagicMock()
        context.content = "Some content"

        mock_existing_chunks = MagicMock()
        context.chunks = mock_existing_chunks

        mock_split_text.return_value = []

        regenerate_chunks_for_context(context)

        mock_existing_chunks.all.assert_called_once()
        mock_existing_chunks.all().delete.assert_called_once()

        mock_split_text.assert_called_once_with(context.content)

        mock_logger.warning.assert_called_once_with(
            "No content to chunk for Context. Process stopped."
        )

        mock_logger.info.assert_not_called()

    @patch("apps.ai.common.utils.logger")
    @patch("apps.ai.common.utils.OpenAI")
    @patch("apps.ai.common.utils.create_chunks_and_embeddings")
    @patch("apps.ai.common.utils.Chunk.split_text")
    def test_regenerate_chunks_for_context_no_existing_chunks(
        self, mock_split_text, mock_create_chunks, mock_openai_class, mock_logger
    ):
        """Test regeneration when there are no existing chunks."""
        context = MagicMock()
        context.content = "This is test content for chunking"

        mock_existing_chunks = MagicMock()
        context.chunks = mock_existing_chunks

        new_chunk_texts = ["chunk1", "chunk2"]
        mock_split_text.return_value = new_chunk_texts

        mock_openai_client = MagicMock()
        mock_openai_class.return_value = mock_openai_client

        regenerate_chunks_for_context(context)

        mock_existing_chunks.all.assert_called_once()
        mock_existing_chunks.all().delete.assert_called_once()

        mock_split_text.assert_called_once_with(context.content)

        mock_create_chunks.assert_called_once_with(
            chunk_texts=new_chunk_texts,
            context=context,
            openai_client=mock_openai_client,
            save=True,
        )

        mock_logger.info.assert_called_once_with(
            "Successfully completed chunk regeneration for new context"
        )


class TestExtractJsonFromMarkdown:
    """Test cases for extract_json_from_markdown function."""

    def test_extract_json_from_markdown_with_json_marker(self):
        """Test extraction when content has ```json marker."""
        content = '```json\n{"key": "value", "number": 42}\n```'
        result = extract_json_from_markdown(content)
        assert result == '{"key": "value", "number": 42}'

    def test_extract_json_from_markdown_with_generic_marker(self):
        """Test extraction when content has generic ``` marker."""
        content = '```\n{"key": "value", "number": 42}\n```'
        result = extract_json_from_markdown(content)
        assert result == '{"key": "value", "number": 42}'

    def test_extract_json_from_markdown_no_markers(self):
        """Test extraction when content has no markdown markers."""
        content = '{"key": "value", "number": 42}'
        result = extract_json_from_markdown(content)
        assert result == '{"key": "value", "number": 42}'

    def test_extract_json_from_markdown_json_marker_priority(self):
        """Test that ```json marker takes priority over generic ```."""
        content = '```\nignore me\n```\n```json\n{"extracted": true}\n```'
        result = extract_json_from_markdown(content)
        assert result == '{"extracted": true}'

    def test_extract_json_from_markdown_strips_whitespace(self):
        """Test that extracted content is stripped of whitespace."""
        content = '```json\n\n  {"key": "value"}  \n\n```'
        result = extract_json_from_markdown(content)
        assert result == '{"key": "value"}'

    def test_preserves_raw_json_with_code_fences(self):
        """Preserve Markdown code fences inside raw JSON string values."""
        payload = json.dumps({"feedback": "Review ```python\nprint(1)\n```"})

        assert extract_json_from_markdown(payload) == payload

    def test_preserves_code_fences_in_wrapped_json(self):
        """Preserve embedded code fences when removing outer Markdown fences."""
        payload = json.dumps({"feedback": "Review ```python\nprint(1)\n```"})
        content = f"Here is the result:\n```json\n{payload}\n```\nDone."

        assert extract_json_from_markdown(content) == payload

    def test_generic_block_with_embedded_json_marker(self):
        """Preserve embedded JSON markers inside a generic Markdown block."""
        payload = json.dumps({"feedback": 'Example ```json\n{"ok": true}\n```'})
        content = f"```\n{payload}\n```"

        assert extract_json_from_markdown(content) == payload

    def test_extracts_single_line_fenced_json(self):
        """Preserve support for single-line fenced JSON."""
        content = '```json {"key": "value"}```'

        assert extract_json_from_markdown(content) == '{"key": "value"}'

    def test_extracts_json_without_closing_fence(self):
        """Preserve extraction when the closing fence is missing."""
        content = '```json\n{"key": "value"}'

        assert extract_json_from_markdown(content) == '{"key": "value"}'

    def test_extracts_inline_json_after_prose(self):
        content = 'Here: ```json {"key":1}```'
        assert extract_json_from_markdown(content) == '{"key":1}'

    def test_extracts_inline_json_before_prose(self):
        content = '```json {"key": "value"}``` Done.'
        assert extract_json_from_markdown(content) == '{"key": "value"}'

    def test_inline_generic_fence_preserves_embedded_json_marker(self):
        payload = json.dumps({"feedback": 'Review ```json\n{"ok": true}\n```'})
        content = f"Here: ```{payload}``` Done."
        assert extract_json_from_markdown(content) == payload

    def test_quoted_prose_before_json_fence(self):
        content = 'Here is the 6" result: ```json {"key":1}```'
        assert extract_json_from_markdown(content) == '{"key":1}'

    def test_quoted_prose_before_generic_fence(self):
        content = 'Here is the 6" result: ``` {"key":1}```'
        assert extract_json_from_markdown(content) == '{"key":1}'

    def test_four_backtick_json_fence(self):
        content = '````json\n{"key":1}\n````'
        assert extract_json_from_markdown(content) == '{"key":1}'

    def test_quoted_backticks_before_json_fence(self):
        content = 'Use "```" fences for the result:\n```json\n{"key":1}\n```'
        assert extract_json_from_markdown(content) == '{"key":1}'

    def test_long_generic_fence_with_embedded_backticks(self):
        payload = json.dumps({"feedback": 'Review ```json\n{"key":1}\n```'})
        content = f"````\n{payload}\n`````"
        assert extract_json_from_markdown(content) == payload

    def test_json_fence_after_valid_generic_block(self):
        content = '``` {"first":1} ```\n````json {"second":2} ````'
        assert extract_json_from_markdown(content) == '{"second":2}'

    def test_rejected_block_does_not_hide_labeled_json(self):
        content = '```\nnot JSON\n```\n{"example":1}\n```json\n{"key":2}\n```'
        assert extract_json_from_markdown(content) == '{"key":2}'

    def test_rejected_block_does_not_capture_unfenced_json(self):
        content = '```json\ninvalid\n```\n{"example":1}'
        assert extract_json_from_markdown(content) == content

    def test_rejected_block_before_generic_json(self):
        content = '```\nnot JSON\n```\n{"example":1}\n```\n{"key":2}\n```'
        assert extract_json_from_markdown(content) == '{"key":2}'

    def test_labeled_opener_after_unclosed_invalid_block(self):
        content = '```\ninvalid\n```json\n{"key":2}\n```'
        assert extract_json_from_markdown(content) == '{"key":2}'

    def test_partially_valid_json_before_labeled_block(self):
        content = '```\n123 invalid\n```\n{"example":1}\n```json\n{"key":2}\n```'
        assert extract_json_from_markdown(content) == '{"key":2}'

    def test_closing_fence_between_json_string_and_prose_quote(self):
        content = '```json "hello"```"'
        assert extract_json_from_markdown(content) == '"hello"'

    def test_first_valid_labeled_payload_before_another_opener(self):
        content = '```json\n{"first":1}\n```json\n{"second":2}\n```'
        assert extract_json_from_markdown(content) == '{"first":1}'

    def test_first_valid_labeled_payload_before_invalid_block(self):
        content = '```json\n{"first":1}\n```json\ninvalid\n```'
        assert extract_json_from_markdown(content) == '{"first":1}'

    def test_generic_block_after_unclosed_invalid_block(self):
        content = '```\ninvalid\n```\n{"key":2}\n```'
        assert extract_json_from_markdown(content) == '{"key":2}'

    def test_generic_block_after_invalid_json_prefix(self):
        content = '```\n123 invalid\n```\n{"key":2}\n```'
        assert extract_json_from_markdown(content) == '{"key":2}'

    def test_recovered_generic_block_preserves_embedded_fences(self):
        payload = json.dumps({"feedback": "Example ```json 1 ```"})
        content = f"```\ninvalid\n```\n{payload}\n```"
        assert extract_json_from_markdown(content) == payload

    def test_rejected_generic_block_does_not_capture_unfenced_json(self):
        content = '```\ninvalid\n```\n{"example":1}'
        assert extract_json_from_markdown(content) == content

    def test_quoted_fence_in_rejected_block_before_generic_json(self):
        content = '```\ninvalid\n"```"\n```\n```\n{"key":2}\n```'
        assert extract_json_from_markdown(content) == '{"key":2}'

    def test_quoted_fence_in_rejected_block_before_unfenced_json(self):
        content = '```\ninvalid\n"```"\n```\n{"example":1}'
        assert extract_json_from_markdown(content) == content

    def test_recovery_ignores_quoted_fence_example(self):
        content = '```\ninvalid\n```\n"```"\n```'
        assert extract_json_from_markdown(content) == content

    def test_recovery_ignores_quoted_json_fence_example(self):
        content = '```\ninvalid\n```\n"````json"\n```'
        assert extract_json_from_markdown(content) == content

    def test_explicit_json_block_preserves_quoted_fence_payload(self):
        content = '```json\n"```"\n```'
        assert extract_json_from_markdown(content) == '"```"'
