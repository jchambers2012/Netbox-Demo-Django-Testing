# NETBOX_VER?=develop
NETBOX_VER?=v4.3.7
NAME=netbox_demo

COMPOSE_FILE=./develop/docker-compose.yml
BUILD_NAME=network-netbox-demo

ifneq (,$(wildcard ./.env))
    include .env
    export
endif

cbuild:
	docker compose -f ${COMPOSE_FILE} \
		-p ${BUILD_NAME} build \
		--build-arg netbox_ver=${NETBOX_VER}
cbuild_new:
	docker compose -f ${COMPOSE_FILE} \
		-p ${BUILD_NAME} build --no-cache \
		--build-arg netbox_ver=${NETBOX_VER}
bash:
	docker compose -f ${COMPOSE_FILE} -p ${BUILD_NAME} up -d --remove-orphans
	docker compose -f ${COMPOSE_FILE} -p ${BUILD_NAME} run netbox bash
test:
	@echo "Testing Netbox .. "
	docker compose -f ${COMPOSE_FILE} -p ${BUILD_NAME} up postgres -d --remove-orphans
	docker compose -f ${COMPOSE_FILE} -p ${BUILD_NAME} run netbox bash /opt/netbox/run_tests.sh
debug:
	@echo "Starting Netbox .. "
	docker compose -f ${COMPOSE_FILE} -p ${BUILD_NAME} up --remove-orphans
down:
	docker compose -f ${COMPOSE_FILE} -p ${BUILD_NAME} down --remove-orphans
destroy:
	@make down
	@docker volume rm ${BUILD_NAME}_pgdata-netbox-demo
	@docker volume rm ${BUILD_NAME}_media-files
	@docker volume rm ${BUILD_NAME}_scripts-files
