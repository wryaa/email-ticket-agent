"""
邮件解析器 - 从原始邮件中提取结构化信息
支持标准 RFC 2822 和简化格式
"""
import re
import email
from email.policy import default
from email.header import decode_header
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class ParsedEmail:
    sender_email: str
    sender_name: str
    subject: str
    body: str
    raw: str
    attachments: List[str]
    date: Optional[str] = None


class EmailParser:

    @staticmethod
    def parse(raw_email: str) -> ParsedEmail:
        if raw_email.strip().startswith(("From:", "Date:", "Message-ID:", "Return-Path:")):
            return EmailParser._parse_standard(raw_email)
        else:
            return EmailParser._parse_simplified(raw_email)

    @staticmethod
    def _parse_standard(raw_email: str) -> ParsedEmail:
        try:
            msg = email.message_from_string(raw_email, policy=default())
        except Exception:
            return EmailParser._parse_simplified(raw_email)

        sender_email_addr = ""
        sender_name = "unknown"
        from_header = msg.get("From", "")
        if from_header:
            match = re.match(r'"?([^"<]*?)"?\s*<?([^>]*)>?', from_header)
            if match:
                sender_name = match.group(1).strip() or "unknown"
                sender_email_addr = match.group(2).strip() or from_header

        subject = msg.get("Subject", "no subject")
        decoded_parts = decode_header(subject)
        subject = "".join(
            part.decode(charset) if isinstance(part, bytes) else str(part)
            for part, charset in decoded_parts
        )

        body = ""
        attachments = []

        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                disposition = str(part.get("Content-Disposition", ""))
                if "attachment" in disposition:
                    filename = part.get_filename() or "unknown"
                    attachments.append(filename)
                elif content_type == "text/plain":
                    try:
                        payload = part.get_payload(decode=True)
                        if payload:
                            charset = part.get_content_charset() or "utf-8"
                            body += payload.decode(charset, errors="replace")
                    except Exception:
                        pass
                elif content_type == "text/html" and not body:
                    try:
                        payload = part.get_payload(decode=True)
                        if payload:
                            charset = part.get_content_charset() or "utf-8"
                            html = payload.decode(charset, errors="replace")
                            from html.parser import HTMLParser
                            class TextExtractor(HTMLParser):
                                def __init__(self):
                                    super().__init__()
                                    self.text = []
                                def handle_data(self, data):
                                    self.text.append(data)
                            extractor = TextExtractor()
                            extractor.feed(html)
                            body = "\n".join(extractor.text)
                    except Exception:
                        pass
        else:
            try:
                payload = msg.get_payload(decode=True)
                if payload:
                    charset = msg.get_content_charset() or "utf-8"
                    body = payload.decode(charset, errors="replace")
            except Exception:
                body = str(msg.get_payload())

        return ParsedEmail(
            sender_email=sender_email_addr,
            sender_name=sender_name,
            subject=subject[:200],
            body=body[:5000],
            raw=raw_email,
            attachments=attachments,
            date=msg.get("Date", ""),
        )

    @staticmethod
    def _parse_simplified(raw_email: str) -> ParsedEmail:
        lines = raw_email.strip().split("\n")
        sender_email = ""
        sender_name = "unknown"
        subject = "no subject"
        body_lines = []
        in_body = False

        for line in lines:
            line_stripped = line.strip()
            if line_stripped.lower().startswith("from:"):
                from_str = line_stripped[5:].strip()
                match = re.match(r'"?([^"<]*?)"?\s*<?([^>]*)>?', from_str)
                if match:
                    sender_name = match.group(1).strip() or "unknown"
                    sender_email = match.group(2).strip()
            elif line_stripped.lower().startswith("subject:"):
                subject = line_stripped[8:].strip()
            elif line_stripped.lower().startswith("body:"):
                in_body = True
                rest = line_stripped[5:].strip()
                if rest:
                    body_lines.append(rest)
            elif in_body:
                body_lines.append(line_stripped)

        body = "\n".join(body_lines)[:5000]
        return ParsedEmail(
            sender_email=sender_email,
            sender_name=sender_name,
            subject=subject[:200],
            body=body,
            raw=raw_email,
            attachments=[],
        )

    @staticmethod
    def extract_metadata(parsed: ParsedEmail) -> Dict[str, Any]:
        return {
            "has_attachment": len(parsed.attachments) > 0,
            "body_length": len(parsed.body),
            "is_html": "<html" in parsed.raw.lower(),
            "contains_error_log": bool(re.search(r'(error|exception|traceback|stack trace)', parsed.body, re.I)),
            "contains_url": bool(re.search(r'https?://[^\s]+', parsed.body)),
            "sentiment_signals": EmailParser._detect_sentiment(parsed.body),
        }

    @staticmethod
    def _detect_sentiment(text: str) -> str:
        urgent_patterns = ["urgent", "asap", "critical", "p0", "down", "broken"]
        angry_patterns = ["frustrated", "angry", "disappointed", "complaint", "refund"]
        positive_patterns = ["thanks", "great", "awesome", "appreciate", "love"]
        text_lower = text.lower()
        if any(p in text_lower for p in urgent_patterns):
            return "urgent"
        if any(p in text_lower for p in angry_patterns):
            return "negative"
        if any(p in text_lower for p in positive_patterns):
            return "positive"
        return "neutral"
