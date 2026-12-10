"""
Scanned PDFs are read from their page pictures (2026-12-09).

A page with no text layer holds its picture as an embedded image. `inference/ocr.py`
takes that image out with pypdf, shrinks it with Pillow and asks a vision model,
through `llm.access.complete`, to write the page out. Pinned here: what is sent
(the picture, under the transcription prompt, to the configured model); that a
page with a text layer is never sent; and that every way a page can go unread (a
cap, a failed or slow call, a cut reply, the day's allowance, too many images,
reading switched off, no one to pay) leaves the reading incomplete, so a chat
upload holding it stays `scan_incomplete`.

No test reaches a real model: the vision model is scripted at the HTTP client
(`llm.testing`), so the request is built by the real funnel and handler.
"""
from __future__ import annotations

import io
import re
import shutil
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from inference import ocr
from inference.ocr import read_pdf
from llm.testing import always, hang, provider_error, scripted_model, text, usage
from workflow_backend import thresholds

User = get_user_model()

MODEL = "meta-llama/llama-4-scout"


def _picture(label: str):
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (480, 240), "white")
    ImageDraw.Draw(image).text((12, 12), label, fill="black")
    return image


def _scanned_pdf(pages: int, *, text_pages: tuple[int, ...] = (),
                 images_per_page: int = 1) -> bytes:
    """A PDF of `pages` pages: a scan (pictures, no text) except `text_pages` (1-based)."""
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for number in range(1, pages + 1):
        if number in text_pages:
            pdf.drawString(72, 720, f"Typed page {number}")
        else:
            for slot in range(images_per_page):
                pdf.drawImage(ImageReader(_picture(f"page {number} part {slot}")),
                              72, 600 - slot * 60, width=240, height=50)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _vector_pdf(pages: int, *, blank_pages: tuple[int, ...] = ()) -> bytes:
    """A PDF whose words are drawn as vector shapes: no text layer, no image.

    pypdf finds neither, so before sprint follow-up 4 this read as blank.
    `blank_pages` (1-based) draw nothing at all.
    """
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for number in range(1, pages + 1):
        if number not in blank_pages:
            pdf.setFillColorRGB(0, 0, 0)
            for row in range(6):
                pdf.rect(72, 700 - row * 40, 400 - row * 30, 18, stroke=0, fill=1)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _page_of(request) -> int:
    """The page number a transcription request names."""
    found = re.search(r"Page (\d+) of a scanned document", request.body["messages"][1]
                      ["content"][0]["text"])
    return int(found.group(1))


def _pictures_sent(request) -> list[str]:
    return [part["image_url"]["url"] for part in request.body["messages"][1]["content"]
            if part.get("type") == "image_url"]


def _transcribes(request):
    return text(f"Scanned words on page {_page_of(request)}")


@override_settings(SCAN_OCR_MODEL=MODEL, SCAN_OCR_PROVIDER="openrouter",
                   SCAN_OCR_DAILY_PAGES=200)
class ReadPdfTests(TestCase):
    def setUp(self) -> None:
        cache.clear()
        self.user = User.objects.create_user("scanner", "scanner@example.com", "pw")

    def model(self, *steps):
        return self.enterContext(scripted_model(*steps))

    def read(self, data: bytes, **kwargs):
        return read_pdf(data, user_id=kwargs.pop("user_id", self.user.id), **kwargs)

    def test_a_scanned_page_is_read_from_its_picture(self):
        model = self.model(always(_transcribes))

        reading = self.read(_scanned_pdf(2))

        self.assertTrue(reading.complete)
        self.assertEqual(reading.ocr_pages, 2)
        self.assertEqual(reading.text,
                         "Scanned words on page 1\n\nScanned words on page 2")
        self.assertEqual(len(model.requests), 2)
        sent = model.requests[0]
        self.assertEqual(sent.model, MODEL)
        self.assertEqual(sent.system_text(), ocr.OCR_SYSTEM)
        self.assertEqual(sent.body["temperature"], 0)
        self.assertEqual(sent.body["max_tokens"], thresholds.SCAN_OCR_PAGE_MAX_TOKENS)
        pictures = _pictures_sent(sent)
        self.assertEqual(len(pictures), 1)
        self.assertTrue(pictures[0].startswith("data:image/jpeg;base64,"))

    def test_a_page_with_a_text_layer_is_never_sent(self):
        model = self.model(always(_transcribes))

        reading = self.read(_scanned_pdf(3, text_pages=(1, 3)))

        self.assertTrue(reading.complete)
        self.assertEqual(len(model.requests), 1)
        self.assertEqual(_page_of(model.requests[0]), 2)
        # In page order: typed, scanned, typed.
        self.assertEqual(
            [line for line in reading.text.splitlines() if line.strip()],
            ["Typed page 1", "Scanned words on page 2", "Typed page 3"])

    def test_a_typed_pdf_makes_no_call(self):
        model = self.model()

        reading = self.read(_scanned_pdf(2, text_pages=(1, 2)))

        self.assertTrue(reading.complete)
        self.assertEqual(model.requests, [])

    # Sprint follow-up 4: a page drawn as vectors is rendered and read.
    def test_a_vector_page_is_rendered_and_read(self):
        model = self.model(always(_transcribes))

        reading = self.read(_vector_pdf(2))

        self.assertTrue(reading.complete)
        self.assertEqual(reading.ocr_pages, 2)
        self.assertEqual(reading.text,
                         "Scanned words on page 1\n\nScanned words on page 2")
        self.assertEqual(len(model.requests), 2)
        for request in model.requests:
            pictures = _pictures_sent(request)
            self.assertEqual(len(pictures), 1)
            self.assertTrue(pictures[0].startswith("data:image/jpeg;base64,"))

    def test_a_blank_page_costs_no_call_and_taints_nothing(self):
        model = self.model(always(_transcribes))

        reading = self.read(_vector_pdf(2, blank_pages=(2,)))

        self.assertTrue(reading.complete)
        self.assertEqual(len(model.requests), 1)
        self.assertEqual(_page_of(model.requests[0]), 1)

    @override_settings(SCAN_OCR_MODEL="")
    def test_a_blank_page_stays_complete_with_the_reader_off(self):
        model = self.model()

        reading = self.read(_vector_pdf(1, blank_pages=(1,)))

        self.assertTrue(reading.complete)
        self.assertEqual(model.requests, [])

    def test_render_pdf_page_renders_jpeg_and_refuses_blank_and_absent(self):
        data = _vector_pdf(2, blank_pages=(2,))

        jpeg = ocr.render_pdf_page(data, 0)

        self.assertIsNotNone(jpeg)
        self.assertTrue(jpeg.startswith(b"\xff\xd8"))  # JPEG magic
        self.assertIsNone(ocr.render_pdf_page(data, 1))   # blank
        self.assertIsNone(ocr.render_pdf_page(data, 9))   # past the end
        self.assertIsNone(ocr.render_pdf_page(b"not a pdf", 0))

    def test_a_page_with_no_words_is_read_and_adds_nothing(self):
        self.model(text(ocr.NO_TEXT))

        reading = self.read(_scanned_pdf(1))

        self.assertTrue(reading.complete)
        self.assertEqual(reading.text, "")

    @override_settings(SCAN_OCR_MODEL="")
    def test_a_blank_model_reads_nothing_and_says_so(self):
        model = self.model()

        reading = self.read(_scanned_pdf(1))

        self.assertFalse(reading.complete)
        self.assertEqual(reading.text, "")
        self.assertEqual(model.requests, [])

    @override_settings(SCAN_OCR_PROVIDER="ollama")
    def test_a_provider_that_cannot_carry_a_picture_is_off(self):
        model = self.model()

        self.assertFalse(self.read(_scanned_pdf(1)).complete)
        self.assertEqual(model.requests, [])

    def test_with_no_one_to_pay_nothing_is_read(self):
        model = self.model()

        reading = self.read(_scanned_pdf(1), user_id=None)

        self.assertFalse(reading.complete)
        self.assertEqual(model.requests, [])

    def test_pages_past_the_cap_are_unread(self):
        model = self.model(always(_transcribes))

        with patch.object(ocr, "SCAN_OCR_MAX_PAGES", 2):
            reading = self.read(_scanned_pdf(3))

        self.assertFalse(reading.complete)
        self.assertEqual(sorted(_page_of(r) for r in model.requests), [1, 2])
        self.assertNotIn("page 3", reading.text)

    def test_pages_past_max_pages_make_it_incomplete(self):
        self.model(always(_transcribes))

        reading = self.read(_scanned_pdf(3, text_pages=(1, 2, 3)), max_pages=2)

        self.assertFalse(reading.complete)
        self.assertNotIn("Typed page 3", reading.text)

    def test_a_reply_cut_at_its_cap_is_kept_but_not_whole(self):
        self.model(text("The first half of the pa",
                        usage=usage(completion_tokens=thresholds.SCAN_OCR_PAGE_MAX_TOKENS)))

        reading = self.read(_scanned_pdf(1))

        self.assertFalse(reading.complete)
        self.assertEqual(reading.text, "The first half of the pa")

    def test_a_failed_call_leaves_the_page_unread(self):
        self.model(always(lambda _r: provider_error(500, "upstream down")))

        reading = self.read(_scanned_pdf(1))

        self.assertFalse(reading.complete)
        self.assertEqual(reading.text, "")

    def test_one_failed_page_does_not_lose_the_others(self):
        def respond(request):
            if _page_of(request) == 2:
                return provider_error(400, "bad picture")
            return _transcribes(request)

        self.model(always(respond))

        reading = self.read(_scanned_pdf(3))

        self.assertFalse(reading.complete)
        self.assertIn("Scanned words on page 1", reading.text)
        self.assertIn("Scanned words on page 3", reading.text)
        self.assertEqual(reading.ocr_pages, 2)

    def test_a_page_still_out_at_the_deadline_is_unread(self):
        self.model(hang())

        with patch.object(ocr, "SCAN_OCR_DOCUMENT_TIMEOUT_S", 0.2):
            reading = self.read(_scanned_pdf(1))

        self.assertFalse(reading.complete)

    @override_settings(SCAN_OCR_DAILY_PAGES=1)
    def test_the_daily_allowance_counts_pages(self):
        model = self.model(always(_transcribes))

        reading = self.read(_scanned_pdf(2))

        self.assertFalse(reading.complete)
        self.assertEqual(len(model.requests), 1)
        # And it holds across documents.
        self.assertFalse(self.read(_scanned_pdf(1)).complete)
        self.assertEqual(len(model.requests), 1)

    def test_a_page_of_many_images_is_not_decoded_or_sent(self):
        model = self.model(always(_transcribes))

        with patch.object(ocr, "_page_pictures") as decode:
            reading = self.read(_scanned_pdf(
                1, images_per_page=thresholds.SCAN_OCR_MAX_IMAGES_PER_PAGE + 1))

        self.assertFalse(reading.complete)
        decode.assert_not_called()
        self.assertEqual(model.requests, [])

    def test_a_page_of_a_few_strips_is_sent_whole(self):
        model = self.model(always(_transcribes))

        reading = self.read(_scanned_pdf(1, images_per_page=2))

        self.assertTrue(reading.complete)
        self.assertEqual(len(_pictures_sent(model.requests[0])), 2)

    def test_a_picture_past_the_pixel_bound_is_not_read(self):
        model = self.model(always(_transcribes))

        with patch.object(ocr, "SCAN_OCR_IMAGE_MAX_PIXELS", 100):
            reading = self.read(_scanned_pdf(1))

        self.assertFalse(reading.complete)
        self.assertEqual(model.requests, [])

    def test_a_file_that_is_not_a_pdf_is_unread(self):
        reading = self.read(b"%PDF-1.4 not really")

        self.assertEqual((reading.text, reading.complete), ("", False))


@override_settings(SCAN_OCR_MODEL=MODEL, SCAN_OCR_PROVIDER="openrouter")
class KnowledgeBaseReadsScansTests(TestCase):
    """`tasks.process_document` gives a scanned PDF its text, for the knowledge base."""

    def setUp(self) -> None:
        cache.clear()
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, True)
        self.enterContext(override_settings(MEDIA_ROOT=media))
        self.user = User.objects.create_user("kbscan", "kbscan@example.com", "pw")
        # Text is what is pinned here; embedding it is the backends' business.
        self.enterContext(patch("inference.backends.get_ingest_backends", return_value=[]))

    def _document(self, data: bytes):
        from inference.models import Document

        return Document.objects.create(
            user=self.user, name="scan.pdf", content_text="",
            file=SimpleUploadedFile("scan.pdf", data, content_type="application/pdf"),
            file_type="pdf", file_size=len(data), status="pending",
        )

    def test_a_scanned_pdf_is_indexed_with_the_words_read_from_its_pages(self):
        from inference.tasks import DocumentIndexingService

        doc = self._document(_scanned_pdf(2))
        with scripted_model(always(_transcribes)) as model:
            DocumentIndexingService.process_document(doc.id)

        doc.refresh_from_db()
        self.assertIn("Scanned words on page 1", doc.content_text)
        self.assertIn("Scanned words on page 2", doc.content_text)
        self.assertEqual(len(model.requests), 2)

    def test_text_already_stored_is_not_read_again(self):
        # A chat upload reads its scan at upload; indexing must not pay twice.
        from inference.tasks import DocumentIndexingService

        doc = self._document(_scanned_pdf(1))
        doc.content_text = "Read at upload"
        doc.save(update_fields=["content_text"])
        with scripted_model() as model:
            DocumentIndexingService.process_document(doc.id)

        doc.refresh_from_db()
        self.assertEqual(doc.content_text, "Read at upload")
        self.assertEqual(model.requests, [])


class OcrModelPinTests(TestCase):
    """The shipped page-reading model: the vision model already in CLAUDE.md "Model IDs"."""

    def test_the_shipped_ocr_model_is_the_one_claude_md_names(self):
        from workflow_backend.settings import base

        self.assertEqual(base.SCAN_OCR_PROVIDER, "openrouter")
        self.assertEqual(base.SCAN_OCR_MODEL, "meta-llama/llama-4-scout")
