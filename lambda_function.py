import json
import boto3
import requests
from openai import OpenAI
import textwrap

def get_leetcode_daily():
    url = "https://leetcode.com/graphql"
    payload = {
        "operationName": "questionOfToday",
        "query": """
            query questionOfToday {
                activeDailyCodingChallengeQuestion {
                    link
                    question {
                        difficulty
                        isPaidOnly
                        title
                        content
                        exampleTestcases
                        topicTags {
                            name
                        }
                    }
                }
            }
        """,
        "variables": {}
    }
    
    response = requests.post(url, json=payload)

    if response.status_code != 200:
        raise Exception(f"Failed to get daily question. Status: {response.status_code}")

    data = response.json()
    daily_question = data["data"]["activeDailyCodingChallengeQuestion"]
    question = daily_question["question"]

    if question["isPaidOnly"]:
        raise Exception("Daily question is paid only.")
    
    return (
        question["title"],
        question["difficulty"],
        question["content"],
        daily_question["link"]
    )

def get_openai_key():
    ssm = boto3.client('ssm', region_name="region-here")
    response = ssm.get_parameter(Name="/openai/leetcode-key", WithDecryption=True)
    return response['Parameter']['Value']

def get_llm_response(title, content):
    try:
        openai_key = get_openai_key()
        client = OpenAI(api_key=openai_key)
        prompt = textwrap.dedent(f"""
            You will be given a LeetCode problem title and its full HTML content. 
            Analyse it and produce an answer strictly in the following HTML structure, with all Python code blocks in <pre><code> tags, not <p> tags,
            so they display with preserved line breaks in HTML emails. 
            Explanations are to be in <p> tags. Do not include anything outside this structure.

            <h3>Brute Force Discussion and Analysis</h3>
            <p>Explain a clear, naive approach to solving the problem, including reasoning steps.</p>

            <h3>Brute Force Code</h3>
            <pre><code>Python code for the brute force solution</code></pre>

            <h3>Brute Force Time and Space Complexity Analysis</h3>
            <p>Explain the complexity in detail.</p>

            <h3>Optimisation Discussion and Analysis</h3>
            <p>Explain how to improve the brute force approach into an efficient one.</p>

            <h3>Optimised Code</h3>
            <pre><code>Python code for the optimised solution</code></pre>

            <h3>Optimised Time and Space Complexity Analysis</h3>
            <p>Explain the complexity in detail.</p>

            <h3>Key Algorithmic Takeaways</h3>
            <p>Summarise key patterns or insights that can be reused for future problems.</p>

            Now, here is the problem:

            Title: {title}

            HTML Content:
            {content}
        """)

        response = client.responses.create(
            model="gpt-5-mini",
            input=[
                {"role": "system", "content": "You are an expert coding interview coach and a helpful and concise algorithm coach."},
                {"role": "user", "content": prompt}
            ]
        )
        return response.output_text
    except Exception as _:
        return "<p>Failed to generate LLM response.</p>"

def lambda_handler(event, context):
    client = boto3.client('ses')

    try:
        title, difficulty, content, link = get_leetcode_daily()
        subject = f"Daily LeetCode: {title}"
        body_html = (
            f'<h2><a href="https://leetcode.com{link}" target="_blank">{title}</a></h2>'
            f'<h3>Difficulty: {difficulty}</h3>'
            f'<h3>Question:</h3>'
            f'{content}'
            f'<h2>LLM Advisor:</h2>'
            f'{get_llm_response(title, content)}'
        )

    except Exception as error:
        subject = "Daily LeetCode: Error"
        body_html = f"<h2>Error</h2><p>{error}</p>"

    message = {
        'Subject': {'Data': subject, 'Charset': 'UTF-8'},
        'Body': {'Html': {'Data': body_html, 'Charset': 'UTF-8'}}
    }

    return client.send_email(
        Source='test@example.com',
        Destination={'ToAddresses': ['test@example.com']},
        Message=message
    )
