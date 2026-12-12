"""Accounts that are credible by who they are: labs, companies and their official research
accounts. Kept short on purpose. Everyone else earns a place through role, curation and sourcing
(voices.credibility). Handles are lowercase; the value is the label shown on the post.
Add an account only with a link to its official site in the PR description.
"""

KNOWN_VOICES: dict[str, str] = {
    "openai": "AI lab",
    "openaidevs": "AI lab (developers)",
    "anthropicai": "AI lab",
    "googledeepmind": "AI lab",
    "googleai": "AI lab",
    "metaai": "AI lab",
    "aiatmeta": "AI lab",
    "mistralai": "AI lab",
    "deepseek_ai": "AI lab",
    "alibaba_qwen": "AI lab",
    "xai": "AI lab",
    "nvidiaai": "Company (AI)",
    "huggingface": "Company (AI)",
    "github": "Company",
    "vercel": "Company",
    "stanfordnlp": "University lab",
    "berkeley_ai": "University lab",
    "mit_csail": "University lab",
    "allen_ai": "Research institute",
    "eleutherai": "Research collective",
    "arxiv": "Preprint server",
}
