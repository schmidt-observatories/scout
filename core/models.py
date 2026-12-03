import math

from django.db import models

DOMAINS = [
    "core AI", "biology", "medicine", "chemistry", "materials", "physics",
    "astronomy", "earth science", "mathematics", "social science", "engineering",
]

# Schmidt Sciences centers and their programs, as listed on schmidtsciences.org (Dec 2026).
CENTERS = {
    "AI & Advanced Computing": {
        "focus": "the science of robust, reliable and safe AI; AI applied to major scientific challenges; "
                 "research platforms (datasets, evaluations, models) that accelerate and measure AI's impact",
        "programs": ["AI Agents", "AI2050", "Science of Trustworthy AI", "AI for Actionable Matter Modeling",
                     "Humanities and AI Virtual Institute", "AI at Work", "Unconventional Compute",
                     "Schmidt Science Computing Network", "Accelerate Program for Scientific Discovery",
                     "ELICSIR Foundation", "AI Interpretability"]},
    "Astrophysics & Space": {
        "focus": "new hardware and software platforms for astronomy: computational tools, ground and space "
                 "instrumentation, fast low-cost technology development, AI and advanced computing in astrophysics",
        "programs": ["The Eric and Wendy Schmidt Observatory System", "Targeted Astrophysics Programs"]},
    "Biosciences": {
        "focus": "predictive understanding of biological and environmental systems from genes to ecosystems; "
                 "biotechnology beyond biomedicine, at the intersection of biology, chemistry, physics and engineering",
        "programs": ["Virtual Institute on Feedstocks of the Future", "Sensors for Biomanufacturing",
                     "Innovation for Bioreactors"]},
    "Climate": {
        "focus": "climate mitigation science, the carbon cycle, Earth's water, ocean biogeochemistry, Earth system "
                 "models and data, decarbonization and energy and resource transitions",
        "programs": ["Decarbonization and Energy Virtual Institute", "Virtual Institute for Earth's Water",
                     "Virtual Institute for the Carbon Cycle", "Ocean Biogeochemistry Virtual Institute",
                     "Virtual Earth Systems Research Institute", "Research Frontiers Network",
                     "Tropical Carbon Observatory"]},
    "Science Systems": {
        "focus": "the people, tools and technology behind discovery: research fellowships, high-quality scientific "
                 "software, adoption of AI in science, science communication",
        "programs": ["Schmidt Science Fellows", "Schmidt Science Polymaths", "AI in Science Fellowship",
                     "Virtual Institute for Scientific Software", "Science Communications",
                     "Israeli Women's Postdoctoral Award", "Schmidt Academy for Software Engineering"]},
}


def trend(counts, totals):
    """Yearly growth in a topic's share of papers, and the fitted share for each month.

    Fits a straight line to log(share) by month, so 0.5 means the share is growing 50% a year.
    Shares rather than raw counts correct for arXiv's overall growth. Months with no papers at
    all (not downloaded) are left out of the fit.
    """
    # ponytail: a small constant share (5 papers in an average month) keeps tiny topics from producing
    # extreme rates; swap for proper shrinkage (or a changepoint model) if rankings look noisy.
    # It is added to the share, not the count: added to the count it would make every small topic
    # look as if it were shrinking whenever the field as a whole grows.
    seen = [t for t in totals if t]
    if len(seen) < 3:
        return 0.0, [None] * len(counts)
    floor = 5 / (sum(seen) / len(seen))
    pts = [(i, math.log(c / t + floor)) for i, (c, t) in enumerate(zip(counts, totals)) if t]
    mx, my = sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)
    slope = sum((x - mx) * (y - my) for x, y in pts) / sum((x - mx) ** 2 for x, _ in pts)
    fitted = [max(0.0, math.exp(my + slope * (i - mx)) - floor) if t else None for i, t in enumerate(totals)]
    return math.exp(12 * slope) - 1, fitted


class Run(models.Model):
    created = models.DateTimeField(auto_now_add=True)
    categories = models.CharField(max_length=300)
    start = models.DateField()
    end = models.DateField()
    months = models.JSONField(default=list)  # "2025-01", ... one per complete month, oldest first
    monthly = models.JSONField(default=list)  # papers per month across all topics
    field_monthly = models.JSONField(default=dict)  # {field name: papers per month in that field}


class Cluster(models.Model):
    label = models.CharField(max_length=200)
    keywords = models.CharField(max_length=300)
    brief = models.TextField(blank=True)
    domain = models.CharField(max_length=40, default="core AI")
    growth = models.FloatField(default=0)  # yearly, over the last 12 months; views refit per period
    x = models.FloatField()
    y = models.FloatField()
    monthly = models.JSONField(default=list)  # papers per month, aligned with Run.months
    top_categories = models.JSONField(default=list)
    related = models.JSONField(default=list)  # ids of nearest clusters
    representative = models.JSONField(default=list)  # arXiv ids
    centers = models.JSONField(default=list)  # [{"center": ..., "program": ...}] from CENTERS
    links = models.JSONField(default=list)  # [[cluster id, similarity], ...] nearest topics
    affinity = models.JSONField(default=dict)  # {center name: text similarity to its focus}
    field = models.CharField(max_length=100, default="")  # the category group its papers come from
    ai_share = models.FloatField(default=0)  # fraction of its papers also listed in an AI category
    bridge = models.JSONField(default=list)  # [cluster id, similarity]: the nearest topic in another field


class Paper(models.Model):
    arxiv_id = models.CharField(max_length=32, primary_key=True)
    title = models.TextField()
    abstract = models.TextField()
    authors = models.TextField()
    categories = models.CharField(max_length=300)
    date = models.DateField(db_index=True)
    cluster = models.ForeignKey(Cluster, null=True, on_delete=models.SET_NULL, related_name="papers")
    dist = models.FloatField(default=0)  # distance to cluster centre; small = typical of the cluster

    @property
    def link(self):
        return f"https://arxiv.org/abs/{self.arxiv_id}"
