terraform {
  required_providers {
    external = {
      source  = "hashicorp/external"
      version = "~> 2.3"
    }
  }
}

data "aws_caller_identity" "current" {}

data "aws_region" "current" {}

locals {
  bucket_name = "${var.project_name}-war-${data.aws_caller_identity.current.account_id}"
}

data "external" "bucket_check" {
  program = [
    "python3",
    "${path.module}/bucket_check.py",
    "plan"
  ]

  query = {
    bucket     = local.bucket_name
    region     = data.aws_region.current.region
    account_id = data.aws_caller_identity.current.account_id
  }
}

resource "terraform_data" "bucket" {
  input = {
    name       = local.bucket_name
    region     = data.aws_region.current.region
    account_id = data.aws_caller_identity.current.account_id
  }

  provisioner "local-exec" {
    when        = destroy
    interpreter = ["/bin/bash", "-c"]
    command     = "aws s3api delete-bucket --bucket \"$BUCKET\" --region \"$REGION\""

    environment = {
      BUCKET = self.input.name
      REGION = self.input.region
    }
  }
}

resource "terraform_data" "ensure_bucket" {
  input = terraform_data.bucket.output

  triggers_replace = data.external.bucket_check.result.generation

  provisioner "local-exec" {
    command = "python3 \"$SCRIPT\" apply"

    environment = {
      SCRIPT     = "${path.module}/bucket_check.py"
      BUCKET     = self.input.name
      REGION     = self.input.region
      ACCOUNT_ID = self.input.account_id
      GENERATION = self.triggers_replace
    }
  }
}

resource "aws_s3_bucket_public_access_block" "war" {
  bucket = local.bucket_name

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true

  depends_on = [terraform_data.ensure_bucket]
}

resource "aws_s3_object" "war" {
  bucket = local.bucket_name

  key          = "app/catalogo-checkout-0.0.1-SNAPSHOT.war"
  source       = var.war_path
  source_hash  = filemd5(var.war_path)
  content_type = "application/java-archive"

  depends_on = [aws_s3_bucket_public_access_block.war]
}
