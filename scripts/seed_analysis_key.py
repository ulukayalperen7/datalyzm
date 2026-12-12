"""Seed the approved demo's signing key without printing it or storing it locally."""

import argparse
import base64
import re
import secrets
from uuid import NAMESPACE_URL, uuid5

import boto3

SECRET_ARN = re.compile(
    r"arn:aws:secretsmanager:eu-north-1:040832393314:secret:datalyzm-demo/analysis-integrity-[A-Za-z0-9]{6}"
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--secret-arn", required=True)
    parser.add_argument("--profile", help="An authenticated temporary AWS CLI profile.")
    args = parser.parse_args()
    if not SECRET_ARN.fullmatch(args.secret_arn):
        parser.error("Use the analysis_secret_arn output from the Datalyzm demo stack.")
    client = boto3.Session(profile_name=args.profile, region_name="eu-north-1").client("secretsmanager")
    metadata = client.describe_secret(SecretId=args.secret_arn)
    if metadata.get("VersionIdsToStages"):
        parser.exit(1, "This secret already has a version. Keep the existing signing key.\n")
    client.put_secret_value(
        SecretId=args.secret_arn,
        ClientRequestToken=str(uuid5(NAMESPACE_URL, args.secret_arn + ":initial-signing-key")),
        SecretString=base64.b64encode(secrets.token_bytes(32)).decode("ascii"),
        VersionStages=["AWSCURRENT"],
    )
    print("Analysis signing key stored in AWS Secrets Manager.")


if __name__ == "__main__":
    main()
