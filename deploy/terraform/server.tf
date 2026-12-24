# One server with a fixed address. Nothing but HTTP(S) is reachable; there is no
# SSH, administrators connect through SSM Session Manager.

data "aws_ssm_parameter" "ami" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64"
}

resource "aws_vpc" "main" {
  cidr_block           = "10.20.0.0/24"
  enable_dns_hostnames = true
}

resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id
}

resource "aws_subnet" "public" {
  vpc_id     = aws_vpc.main.id
  cidr_block = "10.20.0.0/26"
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }
}

resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}

resource "aws_security_group" "web" {
  name        = "lexa-web"
  description = "HTTP and HTTPS in, everything out"
  vpc_id      = aws_vpc.main.id
}

resource "aws_vpc_security_group_ingress_rule" "web" {
  for_each          = { http = 80, https = 443 } # Caddy redirects 80 to 443 and uses it to get certificates
  security_group_id = aws_security_group.web.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = each.value
  to_port           = each.value
}

resource "aws_vpc_security_group_egress_rule" "all" {
  security_group_id = aws_security_group.web.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

resource "aws_instance" "server" {
  ami                    = data.aws_ssm_parameter.ami.insecure_value
  instance_type          = var.instance_type
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.web.id]
  iam_instance_profile   = aws_iam_instance_profile.server.name

  associate_public_ip_address = true

  # "unlimited", the default for t4g, charges extra for long CPU use.
  credit_specification { cpu_credits = "standard" }

  # One hop: a container can't reach the metadata service and borrow the server's role.
  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = 30
    encrypted   = true
  }

  user_data = templatefile("${path.module}/user_data.sh", {
    domain       = var.domain
    region       = var.region
    bucket       = aws_s3_bucket.backups.bucket
    image_prefix = "ghcr.io/${lower(var.repository)}"
  })

  tags = { Name = "lexa" }

  # The database lives on this server's disk. A newer system image or an edited
  # start script must not replace it as a side effect.
  lifecycle {
    ignore_changes  = [ami, user_data]
    prevent_destroy = true
  }
}

resource "aws_eip" "server" {
  instance   = aws_instance.server.id
  domain     = "vpc"
  depends_on = [aws_internet_gateway.main]
}
