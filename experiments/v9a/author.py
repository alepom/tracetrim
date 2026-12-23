"""Part C of protocol v9a: the answers the tasks and their facts are taken from, asked once (no model, no spend).

  python -m experiments.v9a.author          # out/v9a/C/source/<server>.json, private: the payloads are third-party

One call a second, one server after the other. The tasks themselves are in material/tasks_c.json (servers.py writes
them from these answers).
"""
import asyncio
import json

from experiments.mcp_servers.collect import dump
from experiments.paths import ROOT
from mcp import ClientSession
from tracetrim.proxy import transport_for

OUT = ROOT / "out/v9a/C/source"
URLS = {n: json.loads((ROOT / "experiments/mcp_servers/calls.json").read_text())["servers"][s]["url"]
        for n, s in (("pubmed", "pubmed"), ("aws", "docs-b"))}
TOPICS = ["intermittent fasting weight loss randomized", "vitamin D supplementation fracture prevention",
          "cognitive behavioral therapy insomnia older adults", "gut microbiome irritable bowel syndrome",
          "metformin aging trial", "air pollution childhood asthma cohort", "antibiotic stewardship hospital intervention",
          "exercise depression adolescents", "telemedicine hypertension control", "statin elderly primary prevention",
          "sleep apnea cardiovascular risk CPAP"]
REGIONS = [["eu-south-1", "eu-central-1"], ["eu-west-1", "ap-southeast-3"], ["us-east-1", "eu-south-2"], ["eu-north-1", "sa-east-1"],
           ["eu-west-3", "af-south-1"], ["ap-south-2", "eu-west-2"], ["ca-west-1", "eu-south-1"], ["me-central-1", "us-west-2"],
           ["eu-central-2", "ap-northeast-1"], ["il-central-1", "eu-west-1"], ["ap-southeast-4", "eu-south-1"]]
PRODUCTS = [["Amazon Bedrock", "AWS Lambda", "Amazon Kendra"], ["Amazon Bedrock Marketplace", "Amazon ElastiCache", "AWS App Runner"],
            ["Amazon Neptune", "Amazon S3", "Amazon Comprehend"], ["Amazon DynamoDB", "Amazon Textract", "AWS Glue"],
            ["Amazon API Gateway", "Amazon Rekognition", "Amazon Athena"], ["AWS Step Functions", "Amazon Lex", "Amazon Redshift"],
            ["AWS Secrets Manager", "Amazon Bedrock", "AWS Entity Resolution"], ["Amazon Kinesis Data Streams", "Amazon Transcribe", "Amazon MQ"],
            ["Amazon EventBridge", "Amazon Translate", "AWS Batch"], ["Amazon Elastic Container Service (ECS)", "Amazon Personalize", "Amazon Aurora"],
            ["Amazon Kendra", "AWS Glue", "AWS Fargate"]]
LIMITS = ["Lambda function maximum timeout", "SQS maximum message retention period", "S3 maximum object size single PUT operation",
          "DynamoDB maximum item size", "API Gateway REST API maximum integration timeout default", "Step Functions Standard workflow maximum execution time",
          "Secrets Manager maximum secret value size", "Kinesis Data Streams maximum data retention period",
          "EventBridge PutEvents maximum entry size", "ECS maximum containers per task definition", "SNS maximum message size"]


async def ask(url: str, calls):
    done = []
    async with transport_for("author", {"url": url, "auth": "none"}) as (read, write, *_):
        async with ClientSession(read, write) as s:
            await s.initialize()
            tools = [dump(t) for t in (await s.list_tools()).tools]
            for make in calls:
                tool, args = make(done)
                done.append({"tool": tool, "arguments": args, "result": dump(await s.call_tool(tool, args))})
                await asyncio.sleep(1)
    return {"tools": tools, "calls": done}


def found(done) -> list[str]:
    return json.loads(done[-1]["result"]["content"][0]["text"])["pmids"][:8]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    pubmed = [c for t in TOPICS for c in (lambda d, t=t: ("search_articles", {"query": t, "max_results": 8}),
                                          lambda d: ("get_article_metadata", {"pmids": found(d)}))]
    aws = [c for r, p, q in zip(REGIONS, PRODUCTS, LIMITS) for c in (
        lambda d, r=r, p=p: ("aws___get_regional_availability", {"resource_type": "product", "regions": r, "filters": p}),
        lambda d, q=q: ("aws___search_documentation", {"search_phrase": q}))]
    for name, calls in (("pubmed", pubmed), ("aws", aws)):
        path = OUT / f"{name}.json"
        if not path.exists():
            path.write_text(json.dumps(asyncio.run(ask(URLS[name], calls)), ensure_ascii=False, indent=1))
        print(name, len(json.loads(path.read_text())["calls"]), "calls")


if __name__ == "__main__":
    main()
