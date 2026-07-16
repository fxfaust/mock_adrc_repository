# The synthetichealth/synthea image published by the official MITRE team requires MongoDB for CCDA export
# and a separate persistent storage volume container.
# So using the Synthea JAR here since all we will need to do is generate FHIR bundles --> HAPI FHIR

FROM eclipse-temurin:17-jre-jammy

RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /synthea

RUN curl -fsSL -o synthea-with-dependencies.jar \
    https://github.com/synthetichealth/synthea/releases/latest/download/synthea-with-dependencies.jar

# Custom modules go in ./modules/ — Synthea loads them alongside built-in modules at runtime
COPY modules/ ./modules/

# Properties file controls demographics, output format, and age range
COPY synthea.properties ./synthea.properties

ENTRYPOINT ["java", "-jar", "synthea-with-dependencies.jar"]
# 60 MS patients, fixed seed for reproducibility
# No -m flag: all modules run (custom ms_brain_mri + standard health history)
CMD ["-p", "60", "-s", "42"]
