"""PySpark "hello world" for the piloto-medallon stack.

Runs in local mode: 2 cores, 1 GB driver memory (fits the 8 GB Mac).
"""

from pyspark.sql import SparkSession

spark = (
    SparkSession.builder
    .appName("piloto-medallon-hello")
    .master("local[2]")
    .config("spark.driver.memory", "1g")
    .config("spark.ui.enabled", "false")
    .getOrCreate()
)
spark.sparkContext.setLogLevel("WARN")

df = spark.range(1, 11)  # 1..10
total = df.agg({"id": "sum"}).collect()[0][0]

print("HELLO PYSPARK -> suma 1..10 =", total)
print("Spark version:", spark.version)

spark.stop()
