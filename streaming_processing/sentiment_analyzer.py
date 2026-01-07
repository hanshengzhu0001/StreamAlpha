"""
Real-time sentiment analysis using FinBERT or keyword fallback
"""
import asyncio
import logging
from typing import Dict, List, Any, Optional

logger = logging.getLogger(__name__)

# Try to import ML libraries for FinBERT
try:
    import torch
    from transformers import AutoTokenizer, AutoModelForSequenceClassification
    import numpy as np
    ML_AVAILABLE = True
    logger.info("✅ ML libraries available - FinBERT enabled")
except ImportError as e:
    ML_AVAILABLE = False
    logger.warning(f"⚠️  ML libraries not available: {e}")
    logger.info("📝 Using keyword-based sentiment analysis")

class SentimentAnalyzer:
    """Sentiment analysis using FinBERT or keyword matching fallback"""

    def __init__(self, model_name: str = "ProsusAI/finbert"):
        self.model_name = model_name
        self.initialized = False
        self.use_finbert = ML_AVAILABLE
        self.model = None
        self.tokenizer = None

        # Define keyword lists for fallback
        self.positive_words = [
            'strong', 'growth', 'increase', 'profit', 'gain', 'rise', 'surge', 'boost',
            'positive', 'bullish', 'optimistic', 'success', 'breakthrough', 'achievement',
            'win', 'victory', 'excellent', 'great', 'good', 'better', 'best', 'up'
        ]

        self.negative_words = [
            'weak', 'decline', 'decrease', 'loss', 'fall', 'drop', 'plunge', 'crash',
            'negative', 'bearish', 'pessimistic', 'failure', 'disaster', 'problem',
            'worse', 'worst', 'bad', 'terrible', 'awful', 'disappointing', 'concern', 'down'
        ]

        if self.use_finbert:
            logger.info("🎯 FinBERT sentiment analysis enabled")
        else:
            logger.info("📝 Keyword-based sentiment analysis enabled")

    async def initialize(self):
        """Initialize the sentiment analyzer"""
        if self.initialized:
            return

        if self.use_finbert:
            try:
                logger.info(f"Loading FinBERT model: {self.model_name}")
                # Load model and tokenizer in a thread to avoid blocking
                import concurrent.futures
                import torch

                def load_model():
                    tokenizer = AutoTokenizer.from_pretrained(self.model_name)
                    model = AutoModelForSequenceClassification.from_pretrained(
                        self.model_name,
                        torch_dtype=torch.float32,
                        device_map="cpu",
                        low_cpu_mem_usage=True
                    )
                    model.eval()
                    return model, tokenizer

                with concurrent.futures.ThreadPoolExecutor() as executor:
                    self.model, self.tokenizer = await asyncio.get_event_loop().run_in_executor(executor, load_model)

                logger.info("✅ FinBERT model loaded successfully")
                self.initialized = True

            except Exception as e:
                logger.warning(f"Failed to load FinBERT: {e}")
                logger.info("Falling back to keyword-based sentiment analysis")
                self.use_finbert = False
                self.initialized = True
        else:
            logger.info("📝 Using keyword-based sentiment analysis")
            self.initialized = True

    async def analyze_sentiment(self, text: str) -> Dict[str, Any]:
        """Analyze sentiment of text using FinBERT or keyword matching"""
        if not self.initialized:
            await self.initialize()

        if not text or not text.strip():
            return {
                'sentiment': 'neutral',
                'confidence': 0.0,
                'scores': {'positive': 0.0, 'negative': 0.0, 'neutral': 1.0}
            }

        # Use FinBERT if available, otherwise keyword analysis
        if self.use_finbert and self.model and self.tokenizer:
            try:
                return await self._analyze_sentiment_finbert(text)
            except Exception as e:
                logger.warning(f"FinBERT analysis failed, using keyword fallback: {e}")
                return self._analyze_sentiment_keyword(text)
        else:
            return self._analyze_sentiment_keyword(text)

    async def _analyze_sentiment_finbert(self, text: str) -> Dict[str, Any]:
        """Analyze sentiment using FinBERT"""
        import concurrent.futures

        def analyze():
            inputs = self.tokenizer(
                text,
                return_tensors="pt",
                truncation=True,
                max_length=512,
                padding=True
            )

            with torch.no_grad():
                outputs = self.model(**inputs)
                logits = outputs.logits
                probabilities = torch.softmax(logits, dim=1).cpu().numpy()[0]

            # FinBERT labels: 0 = positive, 1 = negative, 2 = neutral
            sentiment_labels = ['positive', 'negative', 'neutral']
            scores = {
                sentiment_labels[i]: float(probabilities[i])
                for i in range(len(sentiment_labels))
            }

            max_idx = np.argmax(probabilities)
            sentiment = sentiment_labels[max_idx]
            confidence = float(probabilities[max_idx])

            return {
                'sentiment': sentiment,
                'confidence': confidence,
                'scores': scores,
                'method': 'finbert'
            }

        with concurrent.futures.ThreadPoolExecutor() as executor:
            result = await asyncio.get_event_loop().run_in_executor(executor, analyze)
            return result

    def _analyze_sentiment_keyword(self, text: str) -> Dict[str, Any]:
        """Simple sentiment analysis using keyword matching"""
        text_lower = text.lower()

        # Count positive and negative words
        positive_count = sum(1 for word in self.positive_words if word in text_lower)
        negative_count = sum(1 for word in self.negative_words if word in text_lower)

        # Calculate scores
        total_words = len(text.split())
        if total_words == 0:
            return {
                'sentiment': 'neutral',
                'confidence': 0.0,
                'scores': {'positive': 0.0, 'negative': 0.0, 'neutral': 1.0}
            }

        positive_score = min(1.0, (positive_count * 3) / max(total_words, 1))
        negative_score = min(1.0, (negative_count * 3) / max(total_words, 1))
        neutral_score = max(0.0, 1.0 - positive_score - negative_score)

        # Determine sentiment
        if positive_score > negative_score and positive_score > 0.05:
            sentiment = 'positive'
            confidence = positive_score
        elif negative_score > positive_score and negative_score > 0.05:
            sentiment = 'negative'
            confidence = negative_score
        else:
            sentiment = 'neutral'
            confidence = neutral_score

        return {
            'sentiment': sentiment,
            'confidence': float(confidence),
            'scores': {
                'positive': float(positive_score),
                'negative': float(negative_score),
                'neutral': float(neutral_score)
            },
            'method': 'keyword_matching'
        }

    async def analyze_batch(self, texts: List[str]) -> List[Dict[str, Any]]:
        """Analyze sentiment for multiple texts"""
        if not texts:
            return []

        results = []
        for text in texts:
            result = await self.analyze_sentiment(text)
            results.append(result)

        return results

    async def get_model_info(self) -> Dict[str, Any]:
        """Get information about the analyzer"""
        return {
            "status": "loaded",
            "model_name": "keyword_matching",
            "device": "cpu",
            "model_type": "Keyword-based",
            "positive_words": len(self.positive_words),
            "negative_words": len(self.negative_words)
        }

    async def cleanup(self):
        """Cleanup resources"""
        self.initialized = False
        logger.info("Sentiment analyzer cleaned up")

# Global instance for reuse
_sentiment_analyzer = None

async def get_sentiment_analyzer() -> SentimentAnalyzer:
    """Get or create global sentiment analyzer instance"""
    global _sentiment_analyzer
    if _sentiment_analyzer is None:
        _sentiment_analyzer = SentimentAnalyzer()
        await _sentiment_analyzer.initialize()
    return _sentiment_analyzer

async def analyze_news_sentiment(news_data: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze sentiment of news data"""
    analyzer = await get_sentiment_analyzer()

    # Combine headline and summary for better analysis
    text_to_analyze = news_data.get('headline', '')
    if news_data.get('summary'):
        text_to_analyze += ". " + news_data['summary']

    sentiment_result = await analyzer.analyze_sentiment(text_to_analyze)

    # Add metadata
    result = {
        **sentiment_result,
        'news_id': news_data.get('id'),
        'timestamp': news_data.get('timestamp'),
        'symbols': news_data.get('symbols', []),
        'analyzed_text': text_to_analyze
    }

    return result

if __name__ == "__main__":
    # Test the sentiment analyzer
    async def test():
        logging.basicConfig(level=logging.INFO)

        analyzer = SentimentAnalyzer()
        await analyzer.initialize()

        test_texts = [
            "Apple reports strong quarterly earnings, stock surges",
            "Tesla faces production delays and quality issues",
            "Microsoft announces new AI partnership"
        ]

        for text in test_texts:
            result = await analyzer.analyze_sentiment(text)
            print(f"Text: {text}")
            print(f"Sentiment: {result}")
            print("---")

        await analyzer.cleanup()

    asyncio.run(test())
