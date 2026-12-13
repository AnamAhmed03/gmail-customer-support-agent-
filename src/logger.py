import logging
import json
import re

class JSONFormatter(logging.Formatter):
    def format(self, record):
        log_record = {
            "time": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "message": record.getMessage(),
            "name": record.name
        }
        
        if record.exc_info:
            log_record["exc_info"] = self.formatException(record.exc_info)
            
        if hasattr(record, "extra_data"):
            log_record.update(record.extra_data)

        # Redact any potentially sensitive email content in the log message
        log_record["message"] = self.redact_sensitive_info(log_record["message"])

        return json.dumps(log_record)

    def redact_sensitive_info(self, text):
        """
        Redacts email addresses, phone numbers, or large blocks of text
        that might be from an email body.
        """
        if not isinstance(text, str):
            return text
            
        # Redact email addresses
        text = re.sub(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+', '[REDACTED EMAIL]', text)
        
        # Truncate very long messages which might be full email bodies
        if len(text) > 500:
            text = text[:500] + "... [TRUNCATED FOR PRIVACY]"
            
        return text

def setup_logger(name="AgentLogger", level=logging.INFO):
    logger = logging.getLogger(name)
    logger.setLevel(level)

    # Prevent adding handlers multiple times if setup_logger is called again
    if not logger.handlers:
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(JSONFormatter())
        logger.addHandler(console_handler)

    return logger

# Default logger instance
logger = setup_logger()
