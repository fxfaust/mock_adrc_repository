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

ENTRYPOINT ["java", "-jar", "synthea-with-dependencies.jar"]
# default synthea commands: java -jar synthea-with-dependencies.jar -p 60 -s 42 
# (60 patients, seeded with 42 to keep generated patient data consistent every time it is run)
CMD ["-p", "60", "-s", "42"]
