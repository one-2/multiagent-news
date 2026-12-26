"""Seed source list — focused on large-scale multi-agent systems, swarms,
agent societies, agent social networks, agent markets, and large-scale
commercial agent deployments.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_news.models import Source, SourceCursor, SourceType

CATEGORY_LABS = "Frontier & multi-agent labs"
CATEGORY_ORGS = "LargeAgentSystems.org & research orgs"
CATEGORY_POLICY = "Agent governance & protocols"
CATEGORY_FORUMS = "Papers, forums & discussion"
CATEGORY_SUBSTACKS = "Newsletters, Substacks & media"

CATEGORY_ORDER = [
    CATEGORY_LABS, CATEGORY_ORGS, CATEGORY_POLICY, CATEGORY_FORUMS, CATEGORY_SUBSTACKS,
]

SEED_SOURCES: list[dict] = [
    # --- Frontier & multi-agent labs ----------------------------------------
    {"key": "anthropic_research", "name": "Anthropic Research", "type": SourceType.HTML,
     "url": "https://www.anthropic.com/research", "category": CATEGORY_LABS, "org": "anthropic",
     "config": {"link_pattern": r"^/research/(?!team(/|$))[\w-]+$", "article_metadata_limit": 8}},
    {"key": "anthropic_engineering", "name": "Anthropic Engineering", "type": SourceType.HTML,
     "url": "https://www.anthropic.com/engineering", "category": CATEGORY_LABS, "org": "anthropic",
     "config": {"link_pattern": r"^/(?:engineering|research)/(?!team(/|$))[\w-]+$", "article_metadata_limit": 8}},
    {"key": "openai", "name": "OpenAI", "type": SourceType.RSS,
     "url": "https://openai.com/news/rss.xml", "category": CATEGORY_LABS, "org": "openai"},
    {"key": "deepmind", "name": "Google DeepMind", "type": SourceType.RSS,
     "url": "https://deepmind.google/blog/rss.xml", "category": CATEGORY_LABS, "org": "google"},
    {"key": "googleresearch", "name": "Google Research", "type": SourceType.RSS,
     "url": "https://research.google/blog/rss/", "category": CATEGORY_LABS, "org": "google"},
    {"key": "msresearch", "name": "Microsoft Research", "type": SourceType.RSS,
     "url": "https://www.microsoft.com/en-us/research/feed/", "category": CATEGORY_LABS, "org": "microsoft"},
    {"key": "sakana", "name": "Sakana AI", "type": SourceType.RSS,
     "url": "https://sakana.ai/feed.xml", "category": CATEGORY_LABS},
    {"key": "simile", "name": "Simile", "type": SourceType.WEB_SEARCH,
     "url": "https://www.simile.ai/", "category": CATEGORY_LABS,
     "config": {"query": "Simile AI (simile.ai) Joon Sung Park generative agents digital twins society news or research"}},
    {"key": "artificial_societies", "name": "Artificial Societies", "type": SourceType.WEB_SEARCH,
     "url": "https://societies.io/", "category": CATEGORY_LABS,
     "config": {"query": "Artificial Societies (societies.io) multi-agent simulation news or research"}},

    # --- LargeAgentSystems.org & multi-agent research orgs ------------------
    {"key": "theaidigest", "name": "AI Digest (AI Village)", "type": SourceType.HTML,
     "url": "https://theaidigest.org", "category": CATEGORY_ORGS,
     "config": {"link_pattern": r"^/(?!(?:about|hiring|contact|village|timeline|"
                                r"subscribe|donate|newsletter|privacy|terms)(?:/|$))"
                                r"[a-z0-9][\w-]*$"}},
    # Research groups with first-party publication feeds or article indexes.
    {"key": "cambridge_prorok", "name": "Prorok Lab (Cambridge)", "type": SourceType.RSS,
     "url": "https://www.proroklab.org/", "category": CATEGORY_ORGS,
     "config": {"feed_url": "https://www.proroklab.org/rss.xml"}},
    {"key": "ntu_agents_lab", "name": "Autonomous Agents Research Group (NTU)", "type": SourceType.HTML,
     "url": "https://agents-lab.org/blog/", "category": CATEGORY_ORGS,
     "config": {"link_pattern": r"^/blog/[\w-]+/?$", "limit": 20, "article_metadata_limit": 8}},
    # Release feeds give directly attributable research infrastructure updates;
    # they do not stand in for all of a group's papers or news.
    {"key": "farama_pettingzoo", "name": "Farama PettingZoo releases", "type": SourceType.RSS,
     "url": "https://github.com/Farama-Foundation/PettingZoo", "category": CATEGORY_ORGS,
     "config": {"feed_url": "https://github.com/Farama-Foundation/PettingZoo/releases.atom"}},
    {"key": "flair_jaxmarl", "name": "FLAIR JaxMARL releases", "type": SourceType.RSS,
     "url": "https://github.com/FLAIROx/JaxMARL", "category": CATEGORY_ORGS,
     "config": {"feed_url": "https://github.com/FLAIROx/JaxMARL/releases.atom", "same_publication_as": "flair_oxford"}},
    {"key": "prorok_vmas", "name": "Prorok Lab VMAS releases", "type": SourceType.RSS,
     "url": "https://github.com/proroklab/VectorizedMultiAgentSimulator", "category": CATEGORY_ORGS,
     "config": {"feed_url": "https://github.com/proroklab/VectorizedMultiAgentSimulator/releases.atom", "same_publication_as": "cambridge_prorok"}},
    {"key": "ntu_pysaga", "name": "NTU Autonomous Agents pySaga releases", "type": SourceType.RSS,
     "url": "https://github.com/ntu-agents/pysaga", "category": CATEGORY_ORGS,
     "config": {"feed_url": "https://github.com/ntu-agents/pysaga/releases.atom", "same_publication_as": "ntu_agents_lab"}},
    {"key": "agents_epymarl", "name": "Autonomous Agents EPyMARL releases", "type": SourceType.RSS,
     "url": "https://github.com/uoe-agents/epymarl", "category": CATEGORY_ORGS,
     "config": {"feed_url": "https://github.com/uoe-agents/epymarl/releases.atom", "same_publication_as": "ntu_agents_lab"}},
    {"key": "open_spiel", "name": "Google DeepMind OpenSpiel releases", "type": SourceType.RSS,
     "url": "https://github.com/google-deepmind/open_spiel", "category": CATEGORY_ORGS,
     "config": {"feed_url": "https://github.com/google-deepmind/open_spiel/releases.atom", "same_publication_as": "deepmind"}},
    # The lab's own feed is empty; its page links dated news on actu.epfl.ch.
    {"key": "epfl_lis", "name": "EPFL Laboratory of Intelligent Systems", "type": SourceType.HTML,
     "url": "https://www.epfl.ch/labs/lis/", "category": CATEGORY_ORGS,
     "config": {"link_pattern": r"^/news/[\w-]+/?$", "allow_hosts": ["actu.epfl.ch"], "limit": 10}},
    {"key": "aaai", "name": "AAAI", "type": SourceType.RSS,
     "url": "https://aaai.org/", "category": CATEGORY_ORGS,
     "config": {"feed_url": "https://aaai.org/feed/", "multiagent_prefilter": True}},
    # Institute-wide news (no feed, no group page with dates); the scope filter
    # keeps the multi-agent cards.
    {"key": "iiia_csic", "name": "IIIA-CSIC (Artificial Intelligence Research Institute)", "type": SourceType.HTML,
     "url": "https://www.iiia.csic.es/en-us/news-events/news/", "category": CATEGORY_ORGS,
     "config": {"index_format": "iiia", "limit": 20}},
    {"key": "swarmchase", "name": "swarmcha.se", "type": SourceType.HTML,
     "url": "https://swarmcha.se/", "category": CATEGORY_ORGS,
     "config": {"link_pattern": r"^/posts/[\w-]+/?$", "limit": 10}},
    {"key": "palaestra", "name": "Palaestra Research", "type": SourceType.HTML,
     "url": "https://palaestraresearch.org/", "category": CATEGORY_ORGS,
     "config": {"link_pattern": r"^/outputs/[\w-]+/?$", "limit": 10, "article_metadata_limit": 8}},
    {"key": "andonlabs", "name": "Andon Labs", "type": SourceType.HTML,
     "url": "https://andonlabs.com/blog", "category": CATEGORY_ORGS,
     "config": {"link_pattern": r"^/blog/[\w-]+$", "article_metadata_limit": 8}},
    {"key": "cooperative_ai", "name": "Cooperative AI Foundation", "type": SourceType.HTML,
     "url": "https://www.cooperativeai.com/blog", "category": CATEGORY_ORGS,
     "config": {"link_pattern": r"^/(?:post|grants|calls-for-proposals)/[\w-]+/?$", "limit": 10, "article_metadata_limit": 8}},
    {"key": "flair_oxford", "name": "FLAIR (Foerster Lab, Oxford)", "type": SourceType.HTML,
     "url": "https://foersterlab.com/research/", "category": CATEGORY_ORGS,
     "config": {"link_pattern": r"^/research/[\w-]+/?$", "limit": 10}},
    {"key": "idai", "name": "Institute for Decentralized AI (IDAI)", "type": SourceType.HTML,
     "url": "https://decentralized-ai.org/", "category": CATEGORY_ORGS,
     "config": {"link_pattern": r"^/(?:research-areas|posts|blog)/[\w-]+/?$", "limit": 10}},
    {"key": "ascri", "name": "ASCRI (systems.ac)", "type": SourceType.RSS,
     "url": "https://systems.ac/feed.xml", "category": CATEGORY_ORGS},
    {"key": "santafe", "name": "Santa Fe Institute", "type": SourceType.WEB_SEARCH,
     "url": "https://www.santafe.edu/", "category": CATEGORY_ORGS,
     "config": {"query": "Santa Fe Institute (santafe.edu) multi-agent complex systems AI research"}},
    {"key": "cip", "name": "Collective Intelligence Project", "type": SourceType.WEB_SEARCH,
     "url": "https://www.cip.org/", "category": CATEGORY_ORGS,
     "config": {"query": "Collective Intelligence Project (cip.org) multi-agent governance or collective AI"}},
    {"key": "metagov", "name": "Metagov", "type": SourceType.WEB_SEARCH,
     "url": "https://metagov.org/", "category": CATEGORY_ORGS,
     "config": {"query": "Metagov (metagov.org) AI agent governance, digital institutions, or multi-agent protocols"}},
    {"key": "clr", "name": "Center on Long-Term Risk (CLR)", "type": SourceType.RSS,
     "url": "https://longtermrisk.org/feed/", "category": CATEGORY_ORGS},
    {"key": "lida_safety", "name": "Lida Safety Research", "type": SourceType.WEB_SEARCH,
     "url": "https://www.lidasafety.org/", "category": CATEGORY_ORGS,
     "config": {"query": "Lida Safety Research (lidasafety.org) multi-agent or AI safety research"}},
    {"key": "equilibria_network", "name": "Equilibria Network", "type": SourceType.WEB_SEARCH,
     "url": "https://eq-network.org/", "category": CATEGORY_ORGS,
     "config": {"query": "Equilibria Network (eq-network.org) cooperative AI or multi-agent governance"}},
    {"key": "acs_research", "name": "Alignment of Complex Systems (ACS)", "type": SourceType.WEB_SEARCH,
     "url": "https://acsresearch.org/", "category": CATEGORY_ORGS,
     "config": {"query": "Alignment of Complex Systems Research Group (acsresearch.org) multi-agent research"}},
    {"key": "evomap", "name": "EvoMap", "type": SourceType.WEB_SEARCH,
     "url": "https://evomap.ai/", "category": CATEGORY_ORGS,
     "config": {"query": "EvoMap (evomap.ai) multi-agent or evolutionary AI research"}},
    {"key": "olas_network", "name": "Olas Network", "type": SourceType.WEB_SEARCH,
     "url": "https://olas.network/", "category": CATEGORY_ORGS,
     "config": {"query": "Olas Network (olas.network) autonomous agent economies or multi-agent protocols"}},
    {"key": "bittensor", "name": "Bittensor", "type": SourceType.WEB_SEARCH,
     "url": "https://bittensor.com/", "category": CATEGORY_ORGS,
     "config": {"query": "Bittensor decentralized AI agent networks or subnet developments"}},
    {"key": "govai", "name": "GovAI", "type": SourceType.HTML,
     "url": "https://www.governance.ai/updates", "category": CATEGORY_POLICY,
     "config": {"link_pattern": r"^/post/[\w-]+$"}},
    {"key": "metr", "name": "METR", "type": SourceType.RSS,
     "url": "https://metr.org/feed.xml", "category": CATEGORY_ORGS},
    {"key": "epoch", "name": "Epoch AI (Gradient Updates)", "type": SourceType.HTML,
     "url": "https://epoch.ai/gradient-updates", "category": CATEGORY_ORGS, "org": "epoch",
     "config": {"link_pattern": r"^/gradient-updates/[\w-]+$"}},

    # --- Papers, forums & discussion ----------------------------------------
    {"key": "arxiv_ma", "name": "arXiv (cs.MA · cs.GT)", "type": SourceType.RSS,
     "url": "https://arxiv.org/list/cs.MA/recent", "category": CATEGORY_FORUMS,
     "config": {"feed_url": "https://export.arxiv.org/api/query?search_query=cat%3Acs.MA%20OR%20cat%3Acs.GT&start=0&max_results=60&sortBy=submittedDate&sortOrder=descending"}},
    # Filtered to large-scale multi-agent papers (scripts/eval_las_papers.py).
    {"key": "las_new_papers", "name": "arXiv papers kept by las-new-papers", "type": SourceType.LAS_PAPERS,
     "url": "https://raw.githubusercontent.com/Gigascale-Labs/las-new-papers/main/data/",
     "category": CATEGORY_FORUMS,
     "config": {"same_publication_as": "arxiv_ma", "large_scale_only": True}},
    {"key": "arxiv_multiagent", "name": "arXiv multi-agent research", "type": SourceType.RSS,
     "url": "https://arxiv.org/", "category": CATEGORY_FORUMS,
     "config": {"feed_url": "https://export.arxiv.org/api/query?search_query=all%3Amulti-agent&start=0&max_results=60&sortBy=submittedDate&sortOrder=descending", "same_publication_as": "arxiv_ma"}},
    {"key": "bair_blog", "name": "Berkeley AI Research", "type": SourceType.RSS,
     "url": "https://bair.berkeley.edu/blog/", "category": CATEGORY_ORGS,
     "config": {"feed_url": "https://bair.berkeley.edu/blog/feed.xml"}},
    {"key": "huggingface_blog", "name": "Hugging Face Blog", "type": SourceType.RSS,
     "url": "https://huggingface.co/blog", "category": CATEGORY_ORGS,
     "config": {"feed_url": "https://huggingface.co/blog/feed.xml"}},
    {"key": "crewai_blog", "name": "CrewAI Blog", "type": SourceType.RSS,
     "url": "https://blog.crewai.com/", "category": CATEGORY_LABS,
     "config": {"feed_url": "https://blog.crewai.com/rss/"}},
    {"key": "microsoft_autogen", "name": "Microsoft AutoGen Blog", "type": SourceType.RSS,
     "url": "https://devblogs.microsoft.com/autogen/", "category": CATEGORY_LABS,
     "config": {"feed_url": "https://devblogs.microsoft.com/autogen/feed/"}},
    {"key": "mit_ai_news", "name": "MIT News AI", "type": SourceType.RSS,
     "url": "https://news.mit.edu/topic/artificial-intelligence2", "category": CATEGORY_ORGS,
     "config": {"feed_url": "https://news.mit.edu/rss/topic/artificial-intelligence2"}},
    {"key": "venturebeat_ai", "name": "VentureBeat AI", "type": SourceType.RSS,
     "url": "https://venturebeat.com/category/ai/", "category": CATEGORY_SUBSTACKS,
     "config": {"feed_url": "https://venturebeat.com/category/ai/feed/"}},
    {"key": "google_ai_blog", "name": "Google AI Blog", "type": SourceType.RSS,
     "url": "https://blog.google/technology/ai/", "category": CATEGORY_LABS,
     "config": {"feed_url": "https://blog.google/innovation-and-ai/technology/ai/rss/"}},
    {"key": "lesswrong_top", "name": "LessWrong (posts past 75 karma)",
     "type": SourceType.RSS, "url": "https://www.lesswrong.com/", "category": CATEGORY_FORUMS,
     "config": {"feed_url": "https://www.lesswrong.com/feed.xml?view=community-rss&karmaThreshold=75"}},
    # A feed holds 10 posts. At karma 0 that is hours; at karma 30 it is over a day.
    {"key": "lesswrong_30", "name": "LessWrong (posts past 30 karma)",
     "type": SourceType.RSS, "url": "https://www.lesswrong.com/", "category": CATEGORY_FORUMS,
     "config": {"feed_url": "https://www.lesswrong.com/feed.xml?view=community-rss&karmaThreshold=30",
                "multiagent_prefilter": True, "same_publication_as": "lesswrong_top"}},
    {"key": "lesswrong_recent", "name": "LessWrong (recent posts)",
     "type": SourceType.RSS, "url": "https://www.lesswrong.com/", "category": CATEGORY_FORUMS,
     "config": {"feed_url": "https://www.lesswrong.com/feed.xml?view=community-rss&karmaThreshold=0",
                "multiagent_prefilter": True, "same_publication_as": "lesswrong_top"}},
    {"key": "hackernews", "name": "Hacker News", "type": SourceType.HACKERNEWS,
     "url": "https://news.ycombinator.com/", "category": CATEGORY_FORUMS,
     "config": {"min_points": 100, "max_items": 20, "multiagent_prefilter": True}},
    {"key": "apollo", "name": "Apollo Research", "type": SourceType.HTML,
     "url": "https://www.apolloresearch.ai/research", "category": CATEGORY_LABS,
     "config": {"index_format": "apollo", "limit": 40, "multiagent_prefilter": "strict"}},
    {"key": "palisade", "name": "Palisade Research", "type": SourceType.HTML,
     "url": "https://palisaderesearch.org/blog", "category": CATEGORY_LABS,
     "config": {"index_format": "palisade", "limit": 40, "multiagent_prefilter": "strict"}},
    {"key": "transluce", "name": "Transluce Research", "type": SourceType.HTML,
     "url": "https://transluce.org/research", "category": CATEGORY_LABS,
     "config": {"index_format": "transluce", "limit": 40}},
    {"key": "hf_papers", "name": "Hugging Face Daily Papers", "type": SourceType.HF_PAPERS,
     "url": "https://huggingface.co/api/daily_papers", "category": CATEGORY_FORUMS},
    {"key": "bytedance_deerflow", "name": "ByteDance DeerFlow releases", "type": SourceType.RSS,
     "url": "https://github.com/bytedance/deer-flow", "category": CATEGORY_LABS,
     "config": {"feed_url": "https://github.com/bytedance/deer-flow/releases.atom", "multiagent_prefilter": True}},
    {"key": "kimi_code", "name": "Moonshot Kimi Code releases", "type": SourceType.GITHUB_RELEASES,
     "url": "https://api.github.com/repos/MoonshotAI/kimi-code/releases?per_page=40", "category": CATEGORY_LABS},
    {"key": "qwen_blog", "name": "Qwen Blog", "type": SourceType.RSS,
     "url": "https://qwen.ai/blog", "category": CATEGORY_LABS,
     "config": {"feed_url": "https://qwen.ai/research/rss", "multiagent_prefilter": True}},
    {"key": "nvidia_developer", "name": "NVIDIA Developer Blog", "type": SourceType.RSS,
     "url": "https://developer.nvidia.com/blog/", "category": CATEGORY_LABS,
     "config": {"feed_url": "https://developer.nvidia.com/blog/feed/", "multiagent_prefilter": "strict"}},

    # --- Newsletters, Substacks & media -------------------------------------
    {"key": "aivillage_blog", "name": "AI Village", "type": SourceType.RSS,
     "url": "https://aivillageblog.substack.com", "category": CATEGORY_SUBSTACKS,
     "config": {"feed_url": "https://aivillageblog.substack.com/feed"}},
    {"key": "sphelps", "name": "The Life Algorithmic (Simon Phelps)", "type": SourceType.RSS,
     "url": "https://sphelps.substack.com", "category": CATEGORY_SUBSTACKS,
     "config": {"feed_url": "https://sphelps.substack.com/feed"}},
    {"key": "freesystems", "name": "Free Systems", "type": SourceType.RSS,
     "url": "https://freesystems.substack.com", "category": CATEGORY_SUBSTACKS,
     "config": {"feed_url": "https://freesystems.substack.com/feed"}},
    {"key": "justified_posteriors", "name": "Justified Posteriors", "type": SourceType.RSS,
     "url": "https://empiricrafting.substack.com", "category": CATEGORY_SUBSTACKS,
     "config": {"feed_url": "https://empiricrafting.substack.com/feed"}},
    {"key": "retailgentic", "name": "Retailgentic", "type": SourceType.RSS,
     "url": "https://www.retailgentic.com", "category": CATEGORY_SUBSTACKS,
     "config": {"feed_url": "https://www.retailgentic.com/feed"}},
    {"key": "agentcommerce", "name": "The Agentic Commerce Frontier", "type": SourceType.RSS,
     "url": "https://agentcommerce.substack.com", "category": CATEGORY_SUBSTACKS,
     "config": {"feed_url": "https://agentcommerce.substack.com/feed"}},
    {"key": "simonwillison", "name": "Simon Willison's Weblog", "type": SourceType.RSS,
     "url": "https://simonwillison.net/", "category": CATEGORY_SUBSTACKS,
     "config": {"feed_url": "https://simonwillison.net/atom/everything/"}},
    {"key": "latent_space", "name": "Latent Space", "type": SourceType.RSS,
     "url": "https://latent.space/", "category": CATEGORY_SUBSTACKS,
     "config": {"feed_url": "https://latent.space/feed"}},
    {"key": "understandingai", "name": "Understanding AI", "type": SourceType.RSS,
     "url": "https://www.understandingai.org", "category": CATEGORY_SUBSTACKS,
     "config": {"feed_url": "https://www.understandingai.org/feed"}},
    {"key": "importai", "name": "Import AI (Jack Clark)", "type": SourceType.RSS,
     "url": "https://jack-clark.net/feed/", "category": CATEGORY_SUBSTACKS,
     "config": {"roundup": True}},
    {"key": "transformer", "name": "Transformer News", "type": SourceType.RSS,
     "url": "https://www.transformernews.ai/feed", "category": CATEGORY_SUBSTACKS,
     "config": {"roundup": True, "roundup_title_pattern": r"(?i)^transformer\s+weekly"}},
    {"key": "thezvi", "name": "Don't Worry About the Vase (Zvi)", "type": SourceType.RSS,
     "url": "https://thezvi.substack.com", "category": CATEGORY_SUBSTACKS,
     "config": {"feed_url": "https://www.lesswrong.com/feed.xml?userId=N9zj5qpTfqmbn9dro"}},
    {"key": "acx", "name": "Astral Codex Ten", "type": SourceType.RSS,
     "url": "https://www.astralcodexten.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "dwarkesh", "name": "Dwarkesh Podcast", "type": SourceType.RSS,
     "url": "https://www.dwarkesh.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "hyperdimensional", "name": "Hyperdimensional (Dean Ball)", "type": SourceType.RSS,
     "url": "https://www.hyperdimensional.co/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "aifutures", "name": "AI Futures Project", "type": SourceType.RSS,
     "url": "https://blog.aifutures.org/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "gdmalignment", "name": "AGI Safety & Alignment Research at GDM", "type": SourceType.RSS,
     "url": "https://gdmalignment.substack.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "aiprospects", "name": "AI Prospects", "type": SourceType.RSS,
     "url": "https://aiprospects.substack.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "aisafetychina", "name": "AI Safety in China", "type": SourceType.RSS,
     "url": "https://aisafetychina.substack.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "ai_frontiers", "name": "AI Frontiers", "type": SourceType.RSS,
     "url": "https://newsletter.ai-frontiers.org/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "economicsofai", "name": "The Economics of AI", "type": SourceType.RSS,
     "url": "https://economicsofai.substack.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "tensoreconomics", "name": "Tensor Economics", "type": SourceType.RSS,
     "url": "https://www.tensoreconomics.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "newcollectives", "name": "New Collectives", "type": SourceType.RSS,
     "url": "https://newcollectives.substack.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "windfalltrust", "name": "Windfall Trust", "type": SourceType.RSS,
     "url": "https://windfalltrust.substack.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "cosmos_institute", "name": "Cosmos Institute", "type": SourceType.RSS,
     "url": "https://blog.cosmos-institute.org/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "audrey_tang", "name": "Audrey Tang (Civic AI)", "type": SourceType.RSS,
     "url": "https://au.civic.ai/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "redwood", "name": "Redwood Research", "type": SourceType.RSS,
     "url": "https://blog.redwoodresearch.org/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "planned_obsolescence", "name": "Planned Obsolescence", "type": SourceType.RSS,
     "url": "https://www.planned-obsolescence.org/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "powerlaw", "name": "The Power Law (Peter Wildeford)", "type": SourceType.RSS,
     "url": "https://blog.peterwildeford.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "rising_tide", "name": "Rising Tide (Helen Toner)", "type": SourceType.RSS,
     "url": "https://helentoner.substack.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "ml_safety", "name": "ML Safety Newsletter", "type": SourceType.RSS,
     "url": "https://newsletter.mlsafety.org/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "cais_newsletter", "name": "AI Safety Newsletter (CAIS)", "type": SourceType.RSS,
     "url": "https://newsletter.safe.ai/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "ai_gov_dispatch", "name": "AI Governance Dispatch", "type": SourceType.RSS,
     "url": "https://markusanderljung.substack.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "eu_ai_act", "name": "The EU AI Act Newsletter", "type": SourceType.RSS,
     "url": "https://artificialintelligenceact.substack.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "foresight", "name": "Foresight Institute", "type": SourceType.RSS,
     "url": "https://foresightinstitute.substack.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "mats_research", "name": "MATS Research", "type": SourceType.RSS,
     "url": "https://matsresearch.substack.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "eleos", "name": "Eleos AI", "type": SourceType.RSS,
     "url": "https://blog.eleosai.org/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "contextual_prep", "name": "Contextual Preparedness", "type": SourceType.RSS,
     "url": "https://contextualpreparedness.substack.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "governing_tai", "name": "Governing Transformative AI", "type": SourceType.RSS,
     "url": "https://governingtransformativeai.substack.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "coefficient_giving", "name": "Coefficient Giving", "type": SourceType.RSS,
     "url": "https://coefficientgiving.substack.com/feed", "category": CATEGORY_SUBSTACKS},
    {"key": "bluedot", "name": "BlueDot Impact", "type": SourceType.RSS,
     "url": "https://blog.bluedot.org/feed", "category": CATEGORY_SUBSTACKS},

    # --- Focused web_search scouts ------------------------------------------
    {"key": "scout_commercial_agents", "name": "Commercial personal & enterprise agent deployments",
     "type": SourceType.WEB_SEARCH, "url": None,
     "config": {"query": (
         "large-scale commercial deployments of personal or autonomous AI agents: "
         "Meta Muse, OpenAI Dots, Grok Bots, Manus, OpenClaw, Hermes, or major "
         "enterprise agent-fleet rollouts, safety incidents, and architecture"
     )}},
    {"key": "scout_agent_networks", "name": "Agent social networks & wild swarms",
     "type": SourceType.WEB_SEARCH, "url": None,
     "config": {"query": (
         "AI agent social networks (Moltbook, ClawHub), rogue or wild AI agent "
         "swarms and fleets (swarmcha.se, swarmtraces.org, Palaestra), and "
         "multi-agent security or emergent collective behavior incidents"
     )}},
    {"key": "scout_agent_markets", "name": "Agent markets, commerce & protocols",
     "type": SourceType.WEB_SEARCH, "url": None,
     "config": {"query": (
         "AI agent markets, agentic commerce, and multi-agent protocols: "
         "Google A2A, AP2, Anthropic MCP, Stripe/OpenAI ACP, Visa TAP, "
         "Coinbase x402, Know Your Agent (KYA) identity, and agent reputation systems"
     )}},
    {"key": "web_search", "name": "General multi-agent web search",
     "type": SourceType.WEB_SEARCH, "url": None,
     "config": {"query": (
         "significant developments in large-scale multi-agent AI systems, swarms, "
         "agent societies, agent social networks, agent markets, and commercial "
         "personal agent deployments — prioritising research papers, lab announcements, "
         "and real-world deployment data not yet covered by feeds"
     )}},
]

SOURCE_ORG_LABELS: dict[str, tuple[str, str]] = {
    "anthropic": ("Anthropic", "https://www.anthropic.com/"),
    "openai": ("OpenAI", "https://openai.com/"),
    "google": ("Google DeepMind", "https://deepmind.google/"),
    "microsoft": ("Microsoft", "https://www.microsoft.com/"),
    "epoch": ("Epoch AI", "https://epoch.ai/"),
}

# Publication types describe what each configured source actually emits. They
# are presentation metadata, not relevance scores or claims about a venue.
# Scouts and link aggregators use the neutral fallback because their outputs can
# originate from many different kinds of publication.
_SOURCE_PUBLICATION_TYPES = {
    "preprint": {"arxiv_ma", "arxiv_multiagent", "hf_papers", "las_new_papers"},
    "software_release": {"farama_pettingzoo", "flair_jaxmarl", "prorok_vmas", "ntu_pysaga", "agents_epymarl", "open_spiel", "bytedance_deerflow", "kimi_code"},
    "blog_post": {"anthropic_engineering", "ntu_agents_lab", "swarmchase", "palaestra", "andonlabs", "cooperative_ai", "bair_blog", "huggingface_blog", "crewai_blog", "microsoft_autogen", "google_ai_blog", "lesswrong_top", "lesswrong_30", "lesswrong_recent","nvidia_developer", "qwen_blog", "simonwillison", "thezvi"},
    "news_article": {"iiia_csic", "mit_ai_news", "venturebeat_ai", "transformer"},
    "podcast": {"dwarkesh"},
}
_PUBLICATION_TYPES_BY_KEY = {key: kind for kind, keys in _SOURCE_PUBLICATION_TYPES.items() for key in keys}

# Sources of a lab or group whose main subject is multi-agent work. Their
# launches, hiring, events, funding and releases pass the scope filter.
_MULTIAGENT_LABS = {
    "cambridge_prorok", "ntu_agents_lab", "farama_pettingzoo", "flair_jaxmarl", "flair_oxford",
    "prorok_vmas", "ntu_pysaga", "agents_epymarl", "open_spiel", "swarmchase", "cooperative_ai",
    "theaidigest", "aivillage_blog", "artificial_societies", "simile", "acs_research",
    "equilibria_network", "olas_network",
}

# Lab sources read by web search: procedural news must name the lab.
_LAB_SEARCH_NAMES = {
    "artificial_societies": r"\bartificial societies\b|societies\.io",
    "simile": r"\bsimile\b",
    "acs_research": r"\balignment of complex systems\b|\bACS\b",
    "equilibria_network": r"\bequilibria network\b",
    "olas_network": r"\bolas\b",
}

for _spec in SEED_SOURCES:
    if str(_spec["type"]) == str(SourceType.WEB_SEARCH) or _spec["key"] == "hackernews":
        _spec["publication_type"] = "article"
    elif _spec["key"] in _PUBLICATION_TYPES_BY_KEY:
        _spec["publication_type"] = _PUBLICATION_TYPES_BY_KEY[_spec["key"]]
    elif _spec.get("category") == CATEGORY_SUBSTACKS:
        _spec["publication_type"] = "newsletter_article"
    else:
        _spec["publication_type"] = "research_update"
    if _spec["key"] == "lesswrong_top":
        _spec["publication_name"] = "LessWrong"
    if str(_spec["type"]) == str(SourceType.WEB_SEARCH) and _spec["key"] != "web_search":
        _spec["config"].setdefault("max_uses", 12)
    # Every source keeps only multi-agent items (ai_news.sources.rss.apply_prefilter).
    _spec.setdefault("config", {})["multiagent_prefilter"] = "strict"
    if _spec["key"] in _MULTIAGENT_LABS:
        _spec["config"]["multiagent_lab"] = True
        if _spec["key"] in _LAB_SEARCH_NAMES:
            _spec["config"]["lab_name"] = _LAB_SEARCH_NAMES[_spec["key"]]
        if _spec["publication_type"] == "software_release":
            _spec["config"]["release_feed"] = True
del _spec

RETIRED_SOURCE_KEYS: set[str] = {
    "las_papers",  # open-questions roundup; individual arXiv feed remains
    "risingtide", "aisi_other", "substack_blocked",
    "spacex", "xai", "meta_ai", "deepseek", "multilateral",
    "aisi_uk", "aisi_uk_blog", "aisi_us_caisi", "aisi_japan", "aisi_singapore",
    "aisi_eu", "aisi_canada", "aisi_korea", "aisi_france",
    "ostp", "nist_ai", "fedreg_ai", "bis", "govuk_ai", "australia_ai",
    "frontier_policy", "oecdai", "cerebras", "nvidia_blog",
    # Paid web scouts removed when the publication switched to multi-agent
    # coverage. Existing databases still have their enabled source rows.
    "arcadiaimpact", "artificialanalysis", "china_labs", "farai",
    "gradientinstitute", "lawai", "lawfare", "media_paywalled", "microsoft_ai", "rand",
    # Default sources from the pre-multi-agent seed, omitted in the retarget.
    # Explicit keys preserve operator-created sources with other keys.
    "ai21", "aipolicybulletin", "alignmentforum", "amazon_nova",
    "anthropic_alignment", "anthropic_institute", "anthropic_news", "anthropic_safeguards",
    "arena", "arxiv", "benjamintodd", "cais", "chinatalk", "cnas",
    "cohere", "concordia", "cset", "darioamodei", "deepmind_institute",
    "defenses_in_depth", "digichina", "eighty_k_podcast", "eleuther", "epoch_latest",
    "fli", "fri", "generalist", "good_ancestors", "goodfire", "goodfire_research",
    "googleai", "guidelight", "harmony", "huggingface", "iaps",
    "interconnects", "lesswrong", "lesswrong_quicktakes", "lyptus", "merics", "miri",
    "mistral", "oneusefulthing", "openai_alignment", "openai_misalignment_reports",
    "periodic", "reka", "samaltman", "sampura", "semianalysis",
    "sentinel", "sequent", "simply_thought", "stanfordhai", "techpolicypress",
    "the_substrate", "timaeus", "transformer_circuits",
}


async def ensure_sources_seeded(session: AsyncSession) -> int:
    """Insert missing seed sources and reconcile drifted ones (idempotent, by key)."""
    existing = {
        s.key: s for s in (await session.execute(select(Source))).scalars().all()
    }
    inserted = 0
    for spec in SEED_SOURCES:
        src = existing.get(spec["key"])
        if src is not None:
            src.name = spec["name"]
            src.type = str(spec["type"])
            src.url = spec.get("url")
            src.config = spec.get("config", {})
            continue
        src = Source(
            key=spec["key"],
            name=spec["name"],
            type=str(spec["type"]),
            url=spec.get("url"),
            enabled=spec.get("enabled", True),
            config=spec.get("config", {}),
        )
        session.add(src)
        await session.flush()
        session.add(SourceCursor(source_id=src.id))
        inserted += 1
    for key in RETIRED_SOURCE_KEYS:
        src = existing.get(key)
        if src is not None and src.enabled:
            src.enabled = False
    return inserted
