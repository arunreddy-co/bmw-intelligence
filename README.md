# 🚗 BMW Intelligence — Conversational BI Dashboard

> Ask business questions in natural language. Get database insights, interactive charts, and AI-generated analysis instantly.

BMW Intelligence is an AI-powered Business Intelligence platform that allows users to explore vehicle data without writing SQL queries.

Instead of manually analyzing spreadsheets or learning database syntax, users can simply ask questions like:

> "Which BMW models provide the best value under £20,000?"

The system understands the question, generates the required SQL query, retrieves the data, and transforms the results into meaningful visualizations and insights.

---

# 🎯 Problem

Business intelligence systems usually require users to understand:

- SQL
- Database schemas
- Query languages
- Data visualization tools

This creates a barrier between decision-makers and their data.

BMW Intelligence removes this barrier by allowing users to communicate with data naturally.

---

# 💡 Solution

BMW Intelligence combines:

- Large Language Models
- Workflow orchestration
- Database querying
- Interactive visualization

to create a conversational analytics experience.

The user only needs to ask a question.

The AI handles:

1. Understanding user intent
2. Generating SQL queries
3. Executing database operations
4. Selecting appropriate visualizations
5. Generating analytical insights

---

# 🏗️ Architecture

```
                    User Question
                         |
                         ↓
              Next.js Interactive Dashboard
                         |
                         ↓
                  n8n AI Workflow
                         |
        ┌────────────────┴────────────────┐
        ↓                                 ↓
 Schema Context                    Conversation History
        |
        ↓
              Groq LLaMA 3.3 70B
                         |
                         ↓
              Natural Language → SQL
                         |
                         ↓
              FastAPI Database Server
                         |
                         ↓
                    SQLite Database
                         |
                         ↓
              Query Results + Validation
                         |
                         ↓
          Chart Generation + AI Insights
                         |
                         ↓
              Interactive Dashboard
```

---

# ⚙️ How It Works

## 1. User asks a question

Example:

```
Show average price by BMW model
```

---

## 2. AI understands the request

The system provides the LLM with:

- Database schema
- Available columns
- Data context
- Previous conversation history

This helps generate relevant queries instead of guessing.

---

## 3. SQL generation

The AI generates a structured SQL query.

Example:

```sql
SELECT 
    model,
    ROUND(AVG(price),0) AS average_price
FROM inventory
GROUP BY model;
```

---

## 4. Database execution

The generated query is executed through a separate FastAPI database service.

This keeps database operations isolated from the frontend.

---

## 5. Visualization generation

The system automatically determines the best visualization:

- Bar charts
- Line charts
- Pie charts
- Scatter plots
- Area charts

---

## 6. AI-powered insights

After visualization, the AI generates analytical observations.

Example:

> "The BMW 3 Series has the highest average price, while the 1 Series provides better affordability."

---

# ✨ Features

## Natural Language Analytics

Ask questions about vehicle data without writing SQL.

Examples:

- "Compare diesel and petrol MPG"
- "Show price trends over years"
- "Which models have the best mileage?"
- "Find expensive models under a specific budget"

---

## AI Generated Visualizations

Automatically creates suitable charts based on query results.

Supported:

- Bar charts
- Line charts
- Scatter plots
- Pie charts
- Area charts

---

## Conversational Follow-ups

The system maintains conversation context.

Example:

```
User:
Show BMW models by price

AI:
Displays chart

User:
Only show models after 2020

AI:
Refines the analysis
```

---

## CSV Dataset Upload

Users can upload datasets and analyze new information through the same conversational workflow.

---

## Hallucination Handling

Unlike simple AI chatbots, BMW Intelligence does not blindly generate answers.

The system handles:

- Unsupported questions
- Invalid queries
- Out-of-scope requests

by returning clear error messages instead of fabricated insights.

---

## Dataset Reset

Users can restore the original BMW dataset anytime.

---

# 📊 Dataset

The default dataset contains:

- 10,781 BMW vehicle listings
- 24 vehicle models
- 9 attributes

Columns:

```
model
year
price
transmission
mileage
fuelType
tax
mpg
engineSize
```

---

# 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16, React |
| Visualization | Recharts |
| AI Model | Groq LLaMA 3.3 70B |
| Orchestration | n8n |
| Backend | FastAPI |
| Database | SQLite |
| Hosting | Vercel + PikaPods |
| Language | JavaScript / Python |

---

# 📂 Project Structure

```
bmw-intelligence/

├── app/
│   └── Next.js frontend application
│
├── db-server/
│   └── FastAPI database service
│
├── n8n-workflow.json
│   └── AI orchestration workflow
│
├── setup_db.py
│   └── Database initialization script
│
├── package.json
│
└── README.md
```

---

# 🔒 Security Considerations

Implemented:

- Environment variable based secrets
- No API keys stored in source code
- Database separation through API layer
- Query restrictions for safer SQL generation
- Input validation

---

# 🚀 Future Improvements

Potential extensions:

- Support multiple business datasets
- Real-time database connections
- Role-based analytics dashboards
- Advanced BI reporting
- Vector search over enterprise documents
- Multi-agent analytics workflows

---

# 📌 Engineering Highlights

This project demonstrates:

- Building AI-powered applications
- Natural Language to SQL systems
- LLM workflow orchestration
- Database-aware prompting
- AI hallucination mitigation
- Full-stack AI product development

---

Built as an exploration of how Generative AI can transform traditional Business Intelligence workflows.