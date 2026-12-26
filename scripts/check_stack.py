#!/usr/bin/env python3
"""Run the bounded two-LND regtest compatibility check."""

import argparse
import json

from common import cli_main
from lab_runtime import compatibility_check


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(compatibility_check(), indent=2))


if __name__ == '__main__':
    cli_main(main, 'Compatibility check')
