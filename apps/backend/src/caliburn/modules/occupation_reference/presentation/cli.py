"""公版維護命令列：轉換 PDF、驗證 JSON、建立向量索引。"""

import argparse
import json
from pathlib import Path

from caliburn.modules.occupation_reference.bootstrap import (
    convert_pdfs,
    json_problems,
    open_indexing,
    read_references,
)
from caliburn.modules.occupation_reference.configuration import (
    load_reference_configuration,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    convert = commands.add_parser("convert-pdf", help="Convert selected OCS PDFs")
    convert.add_argument("source", type=Path)
    convert.add_argument("output", type=Path)
    convert.add_argument("--diagnostics", type=Path, required=True)
    convert.add_argument("--exclude-historical", action="store_true")
    validate = commands.add_parser("validate-json", help="Validate selected OCS JSON")
    validate.add_argument("source", type=Path)
    index = commands.add_parser("index", help="Build only a new Qdrant collection")
    index.add_argument("source", type=Path)
    index.add_argument("--config", type=Path, required=True)
    index.add_argument("--batch-size", type=int, default=32)
    arguments = parser.parse_args(argv)
    if arguments.command == "convert-pdf":
        summary = convert_pdfs(
            arguments.source,
            arguments.output,
            arguments.diagnostics,
            exclude_historical=arguments.exclude_historical,
        )
        print(json.dumps(summary))
        return 1 if summary["rejected"] else 0
    if arguments.command == "validate-json":
        problems = json_problems(arguments.source)
        print(json.dumps({"valid": not problems, "errors": problems}))
        return 1 if problems else 0
    configuration = load_reference_configuration(arguments.config)
    documents = read_references(arguments.source)
    with open_indexing(configuration, batch_size=arguments.batch_size) as indexing:
        count = indexing.build(documents)
    print(json.dumps({"collection": configuration.collection, "point_count": count}))
    return 0
