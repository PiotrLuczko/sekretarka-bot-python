import logging

# the code under test logs warnings on purpose (rejected replies, limits)
logging.disable(logging.CRITICAL)
