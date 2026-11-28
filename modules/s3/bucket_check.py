import json
import os
import subprocess
import sys
import uuid

TAG = "TerraformGeneration"


def aws(*args):
    return subprocess.run(
        ["aws", "s3api", *args,
         "--region", region,
         "--no-cli-pager",
         "--output", "json"],
        capture_output=True,
        text=True
    )


def get_tags():
    result = aws(
        "get-bucket-tagging",
        "--bucket", bucket,
        "--expected-bucket-owner", account_id
    )

    if result.returncode == 0:
        return json.loads(result.stdout)["TagSet"]

    if "(NoSuchBucket)" in result.stderr:
        return None

    if "(NoSuchTagSet)" in result.stderr:
        return []

    sys.exit(result.stderr)


if sys.argv[1] == "plan":
    query = json.load(sys.stdin)

    bucket = query["bucket"]
    region = query["region"]
    account_id = query["account_id"]

    tags = get_tags()

    generation = next(
        (tag["Value"] for tag in (tags or [])
         if tag["Key"] == TAG),
        None
    )

    if not generation:
        generation = str(uuid.uuid4())

    print(json.dumps({"generation": generation}))

elif sys.argv[1] == "apply":
    bucket = os.environ["BUCKET"]
    region = os.environ["REGION"]
    account_id = os.environ["ACCOUNT_ID"]
    generation = os.environ["GENERATION"]

    tags = get_tags()

    if tags is None:
        print("El bucket no existe. Creando bucket...")

        args = ["create-bucket", "--bucket", bucket]

        if region != "us-east-1":
            args += [
                "--create-bucket-configuration",
                f"LocationConstraint={region}"
            ]

        result = aws(*args)

        if result.returncode != 0:
            sys.exit(result.stderr)

        tags = get_tags()

        if tags is None:
            sys.exit("No se pudo verificar el bucket creado.")

    else:
        print("El bucket ya existe.")

    current_generation = next(
        (tag["Value"] for tag in tags
         if tag["Key"] == TAG),
        None
    )

    if current_generation != generation:
        tags = [tag for tag in tags if tag["Key"] != TAG]

        tags.append({
            "Key": TAG,
            "Value": generation
        })

        result = aws(
            "put-bucket-tagging",
            "--bucket", bucket,
            "--expected-bucket-owner", account_id,
            "--tagging", json.dumps({"TagSet": tags})
        )

        if result.returncode != 0:
            sys.exit(result.stderr)

    print("Bucket verificado correctamente.")