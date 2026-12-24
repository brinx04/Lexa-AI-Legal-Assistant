variable "domain" {
  description = "Public host name, for example lexa.example.com. Point its DNS A record at the public_ip output."
  type        = string
}

variable "alert_email" {
  description = "Receives alarms and budget warnings. AWS sends a confirmation link first."
  type        = string
}

variable "region" {
  type    = string
  default = "ap-south-1"
}

variable "instance_type" {
  description = "Must be ARM (t4g). t4g.medium has 2 CPUs and 4 GB."
  type        = string
  default     = "t4g.medium"

  validation {
    condition     = startswith(var.instance_type, "t4g.")
    error_message = "The images are built for ARM, so this must be a t4g type."
  }
}

variable "monthly_budget_usd" {
  description = "An email is sent when spending passes 80% of this, or is forecast to pass it. It doesn't stop anything."
  type        = number
  default     = 30
}

variable "repository" {
  type    = string
  default = "brinx04/Lexa-AI-Legal-Assistant"
}

# GitHub names a repository in its login token either as owner/repo or, for newer
# repositories, as owner@id/repo@id. The switch happened around the day this one
# was created, so both are accepted. IDs: https://api.github.com/repos/<repository>
variable "repository_with_ids" {
  type    = string
  default = "brinx04@190527087/Lexa-AI-Legal-Assistant@1289785125"
}
