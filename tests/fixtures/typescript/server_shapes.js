import express from "express";
const app = express();

res.send = function send(body) {
  const chunk = body;
  return this.end(chunk);
};

app.get("/users/:id", async (req, res) => {
  const user = await db.find(req.params.id);
  if (!user) return res.status(404).end();
  res.json(user);
  return user;
});

export const POST = withAuth(async (req) => {
  return ok(req);
});

const handlers = {
  onClick: function () {
    return 1;
  },
};

class Store {
  reset = () => {
    this.items = [];
  };
}

export default async (req, res) => {
  res.end("hi");
};

if (process.env.NODE_ENV !== "test") {
  app.listen(3000);
  console.log("up");
}
