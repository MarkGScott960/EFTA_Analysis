# setup-renv.R -- build or restore the pinned R environment (arrow and duckdb only).
# Run from the solo-selenium folder:  Rscript --vanilla tests/r/setup-renv.R
# First run: creates renv.lock, .Rprofile, and renv/ (commit renv.lock, .Rprofile, renv/activate.R,
# renv/settings.json). Later runs: restore exactly what renv.lock records.
options(repos = c(CRAN = "https://cloud.r-project.org"))
if (!requireNamespace("renv", quietly = TRUE)) install.packages("renv")
if (file.exists("renv.lock")) {
  renv::restore(prompt = FALSE)
} else {
  renv::init(bare = TRUE, restart = FALSE)
  renv::install(c("arrow", "duckdb"), prompt = FALSE)
  renv::snapshot(type = "all", prompt = FALSE)
}
# Record every package in the project library, and make renv::status() judge by the same rule.
renv::settings$snapshot.type("all")
cat("\nR environment ready.\n", R.version.string, "\n", sep = "")
for (name in c("arrow", "duckdb")) cat(name, as.character(utils::packageVersion(name)), "\n")
