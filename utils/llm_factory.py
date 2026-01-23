"""LLM Factory to support multiple LLM providers (OpenAI, Gemini, Gemma)."""
import logging
import time
from typing import Optional
from collections import deque
from threading import Lock
from langchain_openai import ChatOpenAI
from langchain_google_genai import ChatGoogleGenerativeAI
from utils.config import config

logger = logging.getLogger(__name__)


class RateLimiter:
    """Rate limiter for LLM API calls."""
    
    def __init__(self, max_requests: int, time_window: float = 60.0):
        """
        Initialize rate limiter.
        
        Args:
            max_requests: Maximum number of requests allowed in the time window
            time_window: Time window in seconds (default: 60 seconds)
        """
        self.max_requests = max_requests
        self.time_window = time_window
        self.requests = deque()
        self.lock = Lock()
    
    def acquire(self):
        """
        Acquire permission to make a request. Blocks if rate limit is exceeded.
        """
        while True:
            wait_time = 0
            with self.lock:
                now = time.time()
                
                # Remove old requests outside the time window
                while self.requests and self.requests[0] < now - self.time_window:
                    self.requests.popleft()
                
                # Check if we can proceed
                if len(self.requests) < self.max_requests:
                    # Record this request and return
                    self.requests.append(now)
                    return
                
                # Calculate wait time based on the oldest request
                oldest_request = self.requests[0]
                wait_time = self.time_window - (now - oldest_request) + 0.01  # Add small buffer
            
            # Wait outside the lock to allow other threads to proceed
            if wait_time > 0:
                logger.info(f"Rate limit reached ({self.max_requests} requests per {self.time_window}s). "
                           f"Waiting {wait_time:.2f}s...")
                time.sleep(wait_time)
            # Loop back to try again


# Global rate limiters for different model types
_gemma_rate_limiter = RateLimiter(max_requests=20, time_window=60.0)  # 20 RPM for Gemma models


class RateLimitedLLM:
    """Wrapper for LLM that enforces rate limiting and handles system message conversion."""
    
    def __init__(self, llm, rate_limiter: RateLimiter, convert_system_messages: bool = False):
        """
        Initialize rate-limited LLM wrapper.
        
        Args:
            llm: The underlying LLM instance
            rate_limiter: Rate limiter to use
            convert_system_messages: If True, convert SystemMessage to HumanMessage prefix
                                    (needed for models like gemma-3 that don't support system role)
        """
        self.llm = llm
        self.rate_limiter = rate_limiter
        self.convert_system_messages = convert_system_messages
    
    def _convert_messages(self, messages):
        """
        Convert SystemMessage to HumanMessage prefix for models without system role support.
        
        Args:
            messages: List of LangChain messages
            
        Returns:
            Converted list of messages
        """
        if not self.convert_system_messages:
            return messages
        
        from langchain_core.messages import HumanMessage, SystemMessage, AIMessage
        
        converted = []
        system_content = []
        
        # Collect all system messages and convert to instruction prefix
        for msg in messages:
            if isinstance(msg, SystemMessage):
                system_content.append(msg.content)
            else:
                # If we have system messages, prepend them to the first HumanMessage
                if system_content and isinstance(msg, HumanMessage):
                    combined_content = "\n\n".join(system_content) + "\n\n" + msg.content
                    converted.append(HumanMessage(content=combined_content))
                    system_content = []  # Clear after using
                else:
                    converted.append(msg)
        
        # If there are leftover system messages with no HumanMessage, add them as HumanMessage
        if system_content:
            converted.insert(0, HumanMessage(content="\n\n".join(system_content)))
        
        return converted
    
    def invoke(self, *args, **kwargs):
        """
        Invoke the LLM with rate limiting and message conversion.
        
        Args:
            *args: Positional arguments to pass to LLM
            **kwargs: Keyword arguments to pass to LLM
        
        Returns:
            LLM response
        """
        # Acquire rate limit token (blocks if needed)
        self.rate_limiter.acquire()
        
        # Convert messages if needed (first arg is typically the messages list)
        if args and self.convert_system_messages:
            messages = self._convert_messages(args[0])
            args = (messages,) + args[1:]
        
        # Make the actual call
        return self.llm.invoke(*args, **kwargs)
    
    def __getattr__(self, name):
        """Forward all other attribute accesses to the underlying LLM."""
        return getattr(self.llm, name)



def get_llm(
    model: Optional[str] = None,
    temperature: float = 0.3,
    provider: Optional[str] = None
):
    """
    Get LLM instance based on provider configuration with rate limiting.
    
    Args:
        model: Model name (e.g., "gpt-4o-mini", "gemini-2.0-flash-exp", "gemma-2-27b-it", or "gemma-3-27b-it")
        temperature: Temperature for generation
        provider: LLM provider override ("openai" or "gemini"). 
            Note: Gemma models automatically use the "gemini" provider infrastructure.
    
    Returns:
        LLM instance (ChatOpenAI or ChatGoogleGenerativeAI) with rate limiting wrapper
    
    Raises:
        ValueError: If provider is not supported or API key is missing
    
    Note:
        - Gemma models are rate limited to 20 RPM (requests per minute)
        - Gemma-3 models have system messages converted to HumanMessage prefixes
          (they don't support the system role / developer instructions)
    """
    # Determine provider
    llm_provider = (provider or config.LLM_PROVIDER).lower()
    
    # Use model from config if not specified
    if model is None:
        model = config.FAST_MODEL
    
    # Check which provider to use based on model name or provider setting
    if llm_provider == "gemini" or model.startswith("gemini") or model.startswith("gemma"):
        # Use Google Gemini/Gemma
        if not config.GOOGLE_API_KEY:
            raise ValueError(
                "GOOGLE_API_KEY not set in environment. "
                "Please set GOOGLE_API_KEY in .env file to use Gemini/Gemma models."
            )
        
        # Check if this is a Gemma model (requires rate limiting)
        is_gemma = model.startswith("gemma")
        
        # Check if this is gemma-3 model (doesn't support system messages)
        is_gemma_3 = "gemma-3-" in model
        
        if is_gemma:
            if is_gemma_3:
                logger.info(f"Using Google Gemma-3 model: {model} (rate limited to 20 RPM, system messages converted)")
            else:
                logger.info(f"Using Google Gemma model: {model} (rate limited to 20 RPM)")
        else:
            logger.info(f"Using Google Gemini model: {model}")
        
        # Create the LLM instance
        llm = ChatGoogleGenerativeAI(
            model=model,
            temperature=temperature,
            google_api_key=config.GOOGLE_API_KEY
        )
        
        # Wrap with rate limiter for Gemma models
        if is_gemma:
            return RateLimitedLLM(llm, _gemma_rate_limiter, convert_system_messages=is_gemma_3)
        return llm
    
    elif llm_provider == "openai" or model.startswith("gpt"):
        # Use OpenAI
        if not config.OPENAI_API_KEY:
            raise ValueError(
                "OPENAI_API_KEY not set in environment. "
                "Please set OPENAI_API_KEY in .env file to use OpenAI models."
            )
        
        logger.info(f"Using OpenAI model: {model}")
        return ChatOpenAI(
            model=model,
            temperature=temperature,
            openai_api_key=config.OPENAI_API_KEY
        )
    
    else:
        raise ValueError(
            f"Unsupported LLM provider: {llm_provider}. "
            "Supported providers: 'openai' (for GPT models), 'gemini' (for Gemini and Gemma models)"
        )


def get_fast_llm(temperature: float = 0.3):
    """Get fast LLM for quick responses."""
    return get_llm(model=config.FAST_MODEL, temperature=temperature)


def get_thoughtful_llm(temperature: float = 0.2):
    """Get thoughtful LLM for resource allocation and analysis."""
    return get_llm(model=config.THOUGHTFUL_MODEL, temperature=temperature)
