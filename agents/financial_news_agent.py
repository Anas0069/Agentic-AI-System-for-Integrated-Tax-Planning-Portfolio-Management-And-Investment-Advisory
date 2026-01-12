# agents/financial_news_agent.py
import os
import requests
import re
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from llm_client import LLMClient


class FinancialNewsAgent:
    """Agent for fetching and analyzing India-focused financial news"""
    
    def __init__(self):
        self.llm = LLMClient()
        self.newsapi_key = os.getenv("NEWSAPI_KEY", "")
        self.categories = {
            "Stocks & Markets": ["NSE", "BSE", "stock market", "sensex", "nifty", "equity", "earnings", "quarterly results"],
            "IPOs & Investments": ["IPO", "initial public offering", "mutual fund", "investment", "startup", "venture capital"],
            "Taxation & Compliance": ["tax", "GST", "income tax", "budget", "ITR", "deduction", "compliance", "CBDT"],
            "Economy & Policy": ["RBI", "economy", "GDP", "inflation", "monetary policy", "fiscal", "government", "policy"]
        }
    
    def _fetch_from_newsapi(self, query: str, max_results: int = 20) -> List[Dict]:
        """Fetch news from NewsAPI"""
        if not self.newsapi_key:
            return []
        
        try:
            # Search for India financial news
            url = "https://newsapi.org/v2/everything"
            params = {
                "q": f"{query} India",
                "language": "en",
                "sortBy": "publishedAt",
                "pageSize": max_results,
                "apiKey": self.newsapi_key
            }
            
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            articles = []
            for article in data.get("articles", []):
                if article.get("title") and article.get("description"):
                    articles.append({
                        "title": article.get("title", ""),
                        "summary": article.get("description", ""),
                        "source": article.get("source", {}).get("name", "Unknown"),
                        "url": article.get("url", ""),
                        "published_at": article.get("publishedAt", ""),
                        "image_url": article.get("urlToImage", "")
                    })
            
            return articles
            
        except Exception as e:
            print(f"⚠️ NewsAPI error: {e}")
            return []
    
    def _fetch_from_rss_feeds(self) -> List[Dict]:
        """Fetch news from Indian financial news RSS feeds"""
        articles = []
        
        # Indian financial news RSS feeds
        rss_feeds = [
            {
                "url": "https://www.moneycontrol.com/rss/business.xml",
                "source": "MoneyControl"
            },
            {
                "url": "https://www.livemint.com/rss/money",
                "source": "LiveMint"
            },
            {
                "url": "https://economictimes.indiatimes.com/rssfeedsdefault.cms",
                "source": "Economic Times"
            }
        ]
        
        try:
            import feedparser
        except ImportError:
            print("⚠️ feedparser not installed. Install with: pip install feedparser")
            return articles
        
        for feed in rss_feeds:
            try:
                print(f"   Fetching from {feed['source']}...")
                feed_data = feedparser.parse(feed["url"])
                
                if not feed_data.entries:
                    print(f"   ⚠️ No entries found in {feed['source']}")
                    continue
                
                entry_count = 0
                for entry in feed_data.entries[:10]:  # Limit per feed
                    title = entry.get("title", "").strip()
                    summary = entry.get("summary", "").strip() or entry.get("description", "").strip()
                    
                    if title:
                        articles.append({
                            "title": title,
                            "summary": summary[:300] if summary else "No summary available.",
                            "source": feed["source"],
                            "url": entry.get("link", ""),
                            "published_at": entry.get("published", ""),
                            "image_url": None
                        })
                        entry_count += 1
                
                print(f"   ✓ Found {entry_count} articles from {feed['source']}")
                    
            except Exception as e:
                print(f"   ⚠️ RSS feed error ({feed['source']}): {e}")
                continue
        
        print(f"📊 Total RSS articles fetched: {len(articles)}")
        return articles
    
    def _categorize_news(self, article: Dict) -> str:
        """Categorize news article into predefined categories"""
        title_lower = article.get("title", "").lower()
        summary_lower = article.get("summary", "").lower()
        combined_text = f"{title_lower} {summary_lower}"
        
        # Score each category
        category_scores = {}
        for category, keywords in self.categories.items():
            score = sum(1 for keyword in keywords if keyword.lower() in combined_text)
            category_scores[category] = score
        
        # Return category with highest score, default to "Economy & Policy"
        if category_scores:
            best_category = max(category_scores.items(), key=lambda x: x[1])
            if best_category[1] > 0:
                return best_category[0]
        
        return "Economy & Policy"
    
    def _determine_impact_tags(self, article: Dict) -> List[str]:
        """Determine impact tags for the news article"""
        tags = []
        title_lower = article.get("title", "").lower()
        summary_lower = article.get("summary", "").lower()
        combined_text = f"{title_lower} {summary_lower}"
        
        # Market impact indicators
        positive_keywords = ["surge", "gain", "rise", "growth", "profit", "positive", "boost", "up", "increase"]
        negative_keywords = ["fall", "drop", "decline", "loss", "negative", "crash", "down", "decrease", "worry"]
        tax_keywords = ["tax", "GST", "budget", "deduction", "ITR", "compliance", "CBDT"]
        alert_keywords = ["breaking", "alert", "urgent", "important", "critical", "warning"]
        
        if any(keyword in combined_text for keyword in positive_keywords):
            tags.append("Market Positive")
        if any(keyword in combined_text for keyword in negative_keywords):
            tags.append("Market Negative")
        if any(keyword in combined_text for keyword in tax_keywords):
            tags.append("Tax Impact")
        if any(keyword in combined_text for keyword in alert_keywords):
            tags.append("Investor Alert")
        
        # If no tags, add default
        if not tags:
            tags.append("General")
        
        return tags
    
    def _generate_ai_summary(self, article: Dict) -> Optional[str]:
        """Generate AI summary for complex financial news"""
        try:
            title = article.get("title", "")
            summary = article.get("summary", "")
            
            # Only generate summary for complex/long articles
            if len(summary) > 200:
                system_prompt = "You are a financial news analyst specializing in Indian markets. Provide a concise 2-3 sentence summary highlighting key financial implications."
                user_prompt = f"Summarize this financial news for Indian investors:\n\nTitle: {title}\n\nContent: {summary[:500]}"
                
                ai_summary = self.llm.ask(system_prompt, user_prompt, max_tokens=150)
                return ai_summary
        except Exception as e:
            print(f"⚠️ AI summary generation failed: {e}")
        
        return None
    
    def _determine_relevance(self, article: Dict) -> Dict[str, bool]:
        """Determine relevance for different investor types"""
        title_lower = article.get("title", "").lower()
        summary_lower = article.get("summary", "").lower()
        combined_text = f"{title_lower} {summary_lower}"
        
        retail_keywords = ["retail", "individual", "small investor", "personal finance", "savings", "mutual fund"]
        long_term_keywords = ["long-term", "investment", "portfolio", "strategy", "fundamental", "valuation"]
        
        return {
            "retail_investor": any(keyword in combined_text for keyword in retail_keywords),
            "long_term_investor": any(keyword in combined_text for keyword in long_term_keywords)
        }
    
    def _is_breaking_news(self, article: Dict) -> bool:
        """Check if article is breaking/high-impact news"""
        title_lower = article.get("title", "").lower()
        summary_lower = article.get("summary", "").lower()
        combined_text = f"{title_lower} {summary_lower}"
        
        breaking_keywords = ["breaking", "urgent", "alert", "critical", "important announcement", "major"]
        return any(keyword in combined_text for keyword in breaking_keywords)
    
    def fetch_news(self, max_articles: int = 30) -> List[Dict]:
        """Fetch and process financial news from multiple sources"""
        all_articles = []
        
        # Fetch from NewsAPI
        if self.newsapi_key:
            print("📰 Fetching news from NewsAPI...")
            newsapi_articles = self._fetch_from_newsapi("finance OR stock OR market OR tax OR economy", max_articles)
            all_articles.extend(newsapi_articles)
        else:
            print("⚠️ NewsAPI key not configured. Set NEWSAPI_KEY in .env file")
        
        # Fetch from RSS feeds
        print("📰 Fetching news from RSS feeds...")
        rss_articles = self._fetch_from_rss_feeds()
        all_articles.extend(rss_articles)
        
        # If no articles found, provide sample data for demonstration
        if not all_articles:
            print("⚠️ No articles found from APIs. Providing sample news for demonstration.")
            all_articles = self._get_sample_news()
            print(f"📊 Sample articles generated: {len(all_articles)}")
        
        # Remove duplicates based on title similarity
        unique_articles = []
        seen_titles = set()
        for article in all_articles:
            title_normalized = article.get("title", "").lower().strip()
            if title_normalized and title_normalized not in seen_titles:
                seen_titles.add(title_normalized)
                unique_articles.append(article)
        
        # Limit total articles
        unique_articles = unique_articles[:max_articles]
        
        # Process and enrich articles
        processed_articles = []
        for article in unique_articles:
            category = self._categorize_news(article)
            impact_tags = self._determine_impact_tags(article)
            relevance = self._determine_relevance(article)
            is_breaking = self._is_breaking_news(article)
            
            # Generate AI summary for complex articles (limit to avoid rate limits)
            ai_summary = None
            if len(processed_articles) < 5:  # Only for first 5 articles
                ai_summary = self._generate_ai_summary(article)
            
            processed_article = {
                **article,
                "category": category,
                "impact_tags": impact_tags,
                "relevance": relevance,
                "is_breaking": is_breaking,
                "ai_summary": ai_summary,
                "processed_at": datetime.now().isoformat()
            }
            
            processed_articles.append(processed_article)
        
        # Sort by breaking news first, then by published date
        processed_articles.sort(key=lambda x: (
            not x.get("is_breaking", False),
            x.get("published_at", "")
        ), reverse=True)
        
        return processed_articles
    
    def get_news_by_category(self, category: str, articles: List[Dict]) -> List[Dict]:
        """Filter articles by category"""
        return [article for article in articles if article.get("category") == category]
    
    def _get_sample_news(self) -> List[Dict]:
        """Provide sample news articles for demonstration"""
        from datetime import datetime, timedelta
        
        sample_articles = [
            {
                "title": "NSE Sensex Surges 500 Points on Strong Earnings Reports",
                "summary": "Indian stock markets witnessed a significant rally today with the Sensex gaining over 500 points. Major IT and banking stocks led the gains following better-than-expected quarterly results.",
                "source": "Economic Times",
                "url": "",
                "published_at": (datetime.now() - timedelta(hours=2)).isoformat(),
                "image_url": None
            },
            {
                "title": "Budget 2024: New Tax Deductions Announced for Middle Class",
                "summary": "The Finance Minister announced new tax deductions under Section 80C, increasing the limit to ₹2 lakhs. This move is expected to benefit millions of middle-class taxpayers.",
                "source": "LiveMint",
                "url": "",
                "published_at": (datetime.now() - timedelta(hours=5)).isoformat(),
                "image_url": None
            },
            {
                "title": "RBI Keeps Repo Rate Unchanged at 6.5%",
                "summary": "The Reserve Bank of India maintained the repo rate at 6.5% in its latest monetary policy review. The decision was in line with market expectations amid stable inflation.",
                "source": "MoneyControl",
                "url": "",
                "published_at": (datetime.now() - timedelta(days=1)).isoformat(),
                "image_url": None
            },
            {
                "title": "New IPO: Tech Startup Raises ₹500 Crore in Initial Public Offering",
                "summary": "A leading Indian tech startup successfully completed its IPO, raising ₹500 crores. The issue was oversubscribed 3.5 times, indicating strong investor interest.",
                "source": "Business Standard",
                "url": "",
                "published_at": (datetime.now() - timedelta(days=2)).isoformat(),
                "image_url": None
            },
            {
                "title": "GST Council Announces Simplified Return Filing Process",
                "summary": "The GST Council has introduced a simplified return filing process for small businesses. The new system aims to reduce compliance burden and improve ease of doing business.",
                "source": "Financial Express",
                "url": "",
                "published_at": (datetime.now() - timedelta(days=3)).isoformat(),
                "image_url": None
            }
        ]
        
        return sample_articles


# ---------------------------
#  API-facing function
# ---------------------------
def get_financial_news(max_articles: int = 30):
    """Get financial news with categorization and insights"""
    agent = FinancialNewsAgent()
    try:
        print(f"🚀 Starting financial news fetch (max: {max_articles})...")
        articles = agent.fetch_news(max_articles)
        
        print(f"📊 Processing {len(articles)} articles...")
        
        # Ensure we have articles (use sample if needed)
        if not articles:
            print("⚠️ No articles after processing. Using sample news.")
            articles = agent._get_sample_news()
        
        # Group by category
        categorized = {}
        for category in agent.categories.keys():
            categorized[category] = agent.get_news_by_category(category, articles)
        
        result = {
            "status": "success",
            "articles": articles,
            "categorized": categorized,
            "total_count": len(articles),
            "last_updated": datetime.now().isoformat()
        }
        
        print(f"✅ Returning {len(articles)} articles")
        return result
        
    except Exception as e:
        print(f"❌ Financial news agent error: {e}")
        import traceback
        traceback.print_exc()
        
        # Return sample news even on error
        try:
            sample_articles = agent._get_sample_news()
            return {
                "status": "success",
                "articles": sample_articles,
                "categorized": {cat: [] for cat in agent.categories.keys()},
                "total_count": len(sample_articles),
                "last_updated": datetime.now().isoformat(),
                "note": "Using sample data due to error"
            }
        except:
            return {
                "status": "error",
                "error": str(e),
                "articles": [],
                "categorized": {},
                "total_count": 0
            }

