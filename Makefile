.PHONY: node backend frontend test-contracts test-backend

node:
	cd contracts && npx hardhat node

backend:
	cd backend && ../.venv/Scripts/python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

frontend:
	cd frontend && npm run dev

test-contracts:
	cd contracts && npx hardhat test

test-backend:
	cd backend && ../.venv/Scripts/python.exe -m pytest
