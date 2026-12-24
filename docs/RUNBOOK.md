# Runbook

Setting up, deploying and repairing the full app on one AWS server. Tested on a simulated server, not deployed to AWS. Why it is built this way: [decision 5](decisions/005-hosting.md).

**Tested so far (2026-12-24):** first deployment, rollback of a broken release, backup, test restore and real restore, on a
simulated server (a Linux container with a stand-in for AWS). A normal deployment interrupted the site for about 5 seconds.
The Terraform files pass against a simulated AWS. **Nothing here has run in a real AWS account yet.**

## First setup (about an hour)

You need an AWS account, a domain, and the Google sign-in client. Cost: about $23 a month at list prices, plus the domain.

### 1. AWS account

1. Sign up, turn on MFA for the root user, and create an administrator user in IAM Identity Center for daily use.
2. Sign in as that user, choose the region **Asia Pacific (Mumbai) ap-south-1**, and open **CloudShell** (the terminal icon in
   the top bar). It is already signed in, so no access key is ever created.
3. If the account is on the free plan, `t4g.medium` may not be offered. Then upgrade to the paid plan (credits still
   apply), or add `instance_type = "t4g.small"` below. With 2 GB that is tight, and it is untested.

### 2. Create the server

In CloudShell:

```bash
# Terraform
curl -fsSLo /tmp/tf.zip https://releases.hashicorp.com/terraform/1.17.3/terraform_1.17.3_linux_amd64.zip
mkdir -p ~/bin && unzip -o /tmp/tf.zip terraform -d ~/bin
export PATH=~/bin:$PATH TF_DATA_DIR=/tmp/tf-data     # the home folder is too small for the AWS plugin

git clone https://github.com/brinx04/Lexa-AI-Legal-Assistant.git && cd Lexa-AI-Legal-Assistant/deploy/terraform

# A bucket for Terraform's own records (once)
STATE=lexa-tfstate-$(aws sts get-caller-identity --query Account --output text)
aws s3 mb s3://$STATE
aws s3api put-bucket-versioning --bucket $STATE --versioning-configuration Status=Enabled

cat > terraform.tfvars <<END
domain      = "lexa.example.com"      # your address
alert_email = "you@example.com"
END

terraform init -backend-config=bucket=$STATE -backend-config=region=ap-south-1
terraform apply      # read the plan, then type yes. This starts the monthly cost.
```

Then confirm the email from AWS Notifications, or alarms won't reach you.

### 3. Point the domain at it

At your domain provider, create an **A record** for the address with the `public_ip` that Terraform printed. Wait until
`dig +short lexa.example.com` shows it, because the HTTPS certificate depends on it.

### 4. Google sign-in

In [Google Cloud Console](https://console.cloud.google.com/apis/credentials), open the OAuth client and add:

- Authorised JavaScript origin: `https://lexa.example.com`
- Authorised redirect URI: `https://lexa.example.com/api/auth/callback/google`

Under **Audience**, publish the app, or only listed test users can sign in. If the client secret was ever pasted into a chat
or a file, create a new one here and delete the old one.

### 5. Store the secrets

In CloudShell. The random ones are generated on the spot; the others are typed without being shown or saved in the history.

```bash
put() { aws ssm put-parameter --type SecureString --overwrite --name "/lexa/prod/$1" --value "$2" >/dev/null && echo "$1 saved"; }
for n in POSTGRES_PASSWORD REDIS_PASSWORD LEXA_SECRET_API_KEY NEXTAUTH_SECRET; do put $n "$(openssl rand -hex 32)"; done
for n in GEMINI_API_KEY GOOGLE_CLIENT_ID GOOGLE_CLIENT_SECRET; do read -rsp "$n: " v; echo; put $n "$v"; done
```

Run the first loop **once only**: `POSTGRES_PASSWORD` can't be changed later just by storing a new one.

### 6. Let GitHub deploy

In the repository settings:

1. **Environments** → New environment `production`. Under deployment branches, allow only `main`.
2. **Secrets and variables → Actions → Variables**: add the four values from `terraform output github_variables`.
3. **Actions → Deploy → Run workflow** on `main`.
4. The first run stops at "deploy", because new images are private. Open your GitHub profile → **Packages** → each of the two
   images → Package settings → change visibility to **Public**. They contain only the public code. Then re-run the failed job.

Open `https://lexa.example.com`, try a sample, and sign in once.

## Everyday tasks

Each push to `main` runs the checks and then deploys. To run something on the server, open a shell from CloudShell with
`aws ssm start-session --target <INSTANCE_ID>`, then `sudo -i` and `cd /opt/lexa/current/deploy/server`.

| Task | How |
| --- | --- |
| Go back to an older version | Revert the commit on `main`. Faster: `./deploy.sh <previous commit>`; the release before the current one is kept on the server |
| Read the logs | `. ./lib.sh; compose "$(running_version)" logs --tail 100 api worker` |
| Change a secret | Store it (step 5), then deploy again. For `POSTGRES_PASSWORD`, first change it in the database |
| Test the backups (monthly) | `./restore.sh` restores the newest one next to the live database and compares row counts |
| Restore for real | `./restore.sh nightly/<file> --replace`. The replaced database is kept under another name |
| Change the server | Edit `deploy/terraform`, then `terraform plan` and `apply` |

### Accepting real documents

Only with a **paid** Gemini key: Google may use what is sent with an unpaid key, and people may read it. In Google AI Studio,
link a billing account to the key's project and set a spending limit. Then:

```bash
aws ssm put-parameter --type String --overwrite --name /lexa/prod/SAMPLES_ONLY --value false
```

and deploy again. Daily limits still apply (`DAILY_*` in `backend/app/core/config.py`).

## When an alarm arrives

| Alarm | First steps |
| --- | --- |
| `site-down` | Open the site. EC2 console: is the server running? Then on the server: `docker ps`, and the logs. Restarting the server is safe: everything starts again and unfinished documents are resumed |
| `backup-missing` | `systemctl status lexa-backup`, then run `./backup.sh` and read the error |
| `disk-full` | `docker system df`, then `docker image prune -a` |
| `memory-low` | `docker stats --no-stream`. Usually large scans; they finish on their own |
| `cpu-credits-low` | Slow but working. If it keeps happening, the server is too small |

### The server is gone

`terraform apply` creates a new one (first remove it from the state if AWS lost it: `terraform state rm aws_instance.server`).
The address stays the same. Deploy, then `./restore.sh nightly/<newest> --replace`. Up to a day of data is lost, and search in
Ask Lexa uses keywords only for restored documents until they are read again.

## Turning it off

Remove the two `prevent_destroy` lines, empty the backup bucket, run `terraform destroy`, and delete the `/lexa/prod`
parameters and the state bucket. This deletes all data.
